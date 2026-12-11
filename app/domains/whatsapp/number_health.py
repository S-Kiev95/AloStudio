"""Health of the WhatsApp Cloud numbers, checked every hour (F5).

Since October 2025 Meta sets the daily messaging limit per business
portfolio, shared by all its numbers, and a drop in quality no longer
lowers it. What holds a number back now is its ``health_status``: the
number, its WhatsApp account, the portfolio or the app LIMITED or
BLOCKED. Every hour the worker reads quality, limit and health of each
number (``phone_status``), keeps the reading in
``provider_config["number_health"]`` and tells the account's
administrators what got worse or recovered since the previous reading.

The stored limit also paces mass sends: ``daily_capacity`` says how many
more contacts the portfolio can start conversations with right now (the
campaign form only looks at the stored reading, without calling Meta).
Meta returns no error when the limit runs out (the messages just don't
arrive), so the campaign scheduler stops on its own before reaching it.
While the reading says Meta blocks the number (``sends_blocked``), mass
sends wait for a reading that finds the block lifted.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import distinct, func, literal, or_, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.contacts.models import ContactInbox
from app.domains.conversations.models import (
    MESSAGE_STATUS_FAILED,
    MESSAGE_TYPE_OUTGOING,
    Conversation,
    Message,
)
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, Inbox, WhatsappChannel
from app.domains.whatsapp.business import SEND_STATES, phone_status

log = logging.getLogger(__name__)

HEALTH_KEY = "number_health"

# Contacts a portfolio may start conversations with in 24 h, per Meta
# tier (TIER_50 and TIER_1K are older numbers' values); None: no limit.
TIER_LIMITS: dict[str, int | None] = {
    "TIER_50": 50,
    "TIER_250": 250,
    "TIER_1K": 1000,
    "TIER_2K": 2000,
    "TIER_10K": 10000,
    "TIER_100K": 100000,
    "TIER_UNLIMITED": None,
}
_QUALITY_ORDER = ("GREEN", "YELLOW", "RED")
_SEND_KIND = {"AVAILABLE": "send_ok", "LIMITED": "send_limited", "BLOCKED": "send_blocked"}
_WINDOW = timedelta(hours=24)


def tier_limit(tier: Any) -> int | None:
    """Contacts per day for a Meta tier; None when unlimited or unknown."""
    return TIER_LIMITS.get(str(tier or "").upper())


def _limit_rank(tier: Any) -> float | None:
    key = str(tier or "").upper()
    if key not in TIER_LIMITS:
        return None
    limit = TIER_LIMITS[key]
    return float("inf") if limit is None else float(limit)


def reading(status: dict[str, Any], before: dict[str, Any] | None = None) -> dict[str, Any]:
    """What gets stored from ``phone_status``. A value Meta didn't give
    this time keeps the previous one, so a failed field neither hides a
    problem nor announces a recovery that didn't happen."""
    health = status.get("health") or {}
    after: dict[str, Any] = {
        "quality": status.get("quality_rating"),
        "limit": status.get("messaging_limit"),
        "can_send": health.get("can_send"),
        "problems": health.get("problems") or [],
        "business_id": health.get("business_id"),
        "checked_at": datetime.now(UTC).isoformat(),
    }
    if before:
        for field in ("quality", "limit", "business_id"):
            if after[field] is None:
                after[field] = before.get(field)
        if after["can_send"] is None:
            after["can_send"] = before.get("can_send")
            after["problems"] = before.get("problems") or []
    return after


def changes(before: dict[str, Any] | None, after: dict[str, Any]) -> list[dict[str, Any]]:
    """What got worse or recovered between two readings, the most serious
    first. The first reading of a number has nothing to compare with."""
    if not before:
        return []
    out: list[dict[str, Any]] = []
    was, now = before.get("can_send"), after.get("can_send")
    if was in SEND_STATES and now in SEND_STATES and was != now:
        out.append({"kind": _SEND_KIND[now], "before": was, "after": now})
    was, now = before.get("quality"), after.get("quality")
    if was in _QUALITY_ORDER and now in _QUALITY_ORDER and was != now:
        worse = _QUALITY_ORDER.index(now) > _QUALITY_ORDER.index(was)
        out.append({"kind": "quality_down" if worse else "quality_up", "before": was, "after": now})
    was_rank, now_rank = _limit_rank(before.get("limit")), _limit_rank(after.get("limit"))
    if was_rank is not None and now_rank is not None and was_rank != now_rank:
        out.append(
            {
                "kind": "limit_down" if now_rank < was_rank else "limit_up",
                "before": before.get("limit"),
                "after": after.get("limit"),
            }
        )
    return out


async def _store_reading(
    session: AsyncSession, channel: WhatsappChannel
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Read the number on Meta and keep it → (previous reading, new one).

    Only ``number_health`` is written, merged by the database: the calls
    to Meta take a while, and writing the whole ``provider_config`` back
    could undo a token someone saved in the meantime."""
    config = channel.provider_config or {}
    before = config.get(HEALTH_KEY) if isinstance(config.get(HEALTH_KEY), dict) else None
    after = reading(await phone_status(channel), before)
    stored = WhatsappChannel.__table__.c.provider_config  # type: ignore[attr-defined]
    await session.exec(
        update(WhatsappChannel)
        .where(col(WhatsappChannel.id) == channel.id)
        .values(
            provider_config=func.coalesce(stored, literal({}, JSONB)).op("||")(
                literal({HEALTH_KEY: after}, JSONB)
            )
        )
        .execution_options(synchronize_session=False)
    )
    await session.refresh(channel, ["provider_config"])
    return before, after


async def refresh_all(session: AsyncSession) -> list[int]:
    """Worker job: read every WhatsApp Cloud number and tell the account's
    administrators what changed. Returns the ids of the notifications
    created, whose mail and push go out once they are committed.

    The limit belongs to the portfolio: when it moves, every number of the
    portfolio sees it, and the account hears it once. Each number is
    committed on its own, so its row isn't held while the next ones wait
    on Meta."""
    from app.domains.usage.whatsapp import cloud_numbers

    created: list[int] = []
    told: set[tuple[int, str, str]] = set()
    for channel, inbox in await cloud_numbers(session):
        try:
            async with session.begin_nested():
                before, after = await _store_reading(session, channel)
                for change in changes(before, after):
                    if change["kind"].startswith("limit_"):
                        config = channel.provider_config or {}
                        portfolio = str(
                            after.get("business_id")
                            or config.get("business_account_id")
                            or f"inbox-{inbox.id}"
                        )
                        key = (inbox.account_id, portfolio, str(change["after"]))
                        if key in told:
                            continue
                        told.add(key)
                    created += await _tell_admins(session, inbox, change)
        except ChatwootHTTPException as exc:
            # Not connected, or Meta didn't answer: the last reading stays.
            log.warning(
                "whatsapp.number_health.read_failed inbox_id=%s detail=%s", inbox.id, exc.detail
            )
            continue
        except Exception:
            log.exception("whatsapp.number_health.failed inbox_id=%s", inbox.id)
            continue
        await session.commit()
    return created


async def _tell_admins(session: AsyncSession, inbox: Inbox, change: dict[str, Any]) -> list[int]:
    from app.domains.notifications.models import NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH
    from app.domains.notifications.service import create_notification
    from app.domains.usage.limits import _admin_ids

    ids: list[int] = []
    for user_id in await _admin_ids(session, inbox.account_id):
        notification = await create_notification(
            session,
            account_id=inbox.account_id,
            user_id=user_id,
            notification_type=NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH,
            primary_actor_type="Inbox",
            primary_actor_id=inbox.id,  # type: ignore[arg-type]
            meta={
                "title": inbox.name,
                "kind": change["kind"],
                "before": change["before"],
                "after": change["after"],
            },
        )
        assert notification.id is not None
        ids.append(notification.id)
    return ids


# ---------------------------------------------------------------------------
# Daily capacity, for mass sends
# ---------------------------------------------------------------------------
@dataclass
class Capacity:
    limit: int
    used: int
    # When the oldest contact of the last 24 h stops counting.
    frees_at: datetime | None

    @property
    def available(self) -> int:
        return max(self.limit - self.used, 0)

    def take(self) -> None:
        """One more contact reached, now."""
        self.used += 1
        if self.frees_at is None:
            self.frees_at = datetime.now(UTC) + _WINDOW

    def days_for(self, recipients: int) -> int:
        """Days a send to ``recipients`` takes: what is left today, then
        the whole limit each day."""
        if recipients <= self.available:
            return 1
        return 1 + math.ceil((recipients - self.available) / self.limit)


async def daily_capacity(
    session: AsyncSession, inbox: Inbox, *, read_now: bool = True
) -> Capacity | None:
    """How many more contacts the inbox's number can start conversations
    with now, or None when there is no cap to respect: not WhatsApp Cloud,
    an unlimited portfolio, or a limit Meta didn't give.

    Counts the contacts that got a template in the last 24 h from any
    number of the portfolio. Meta only counts those outside an open
    customer-service window, so this errs on the side of waiting.

    A number with no stored reading yet (connected after the last hourly
    check) is read on Meta first, unless ``read_now`` is off."""
    channel = await _cloud_channel(session, inbox)
    if channel is None:
        return None
    health = (channel.provider_config or {}).get(HEALTH_KEY)
    if not isinstance(health, dict):
        if not read_now:
            return None
        try:
            _, health = await _store_reading(session, channel)
        except ChatwootHTTPException:
            return None
    limit = tier_limit(health.get("limit"))
    if limit is None:
        return None
    inbox_ids = await _portfolio_inboxes(session, channel, inbox, health)
    used, oldest = (
        await session.exec(
            select(
                func.count(distinct(col(ContactInbox.source_id))),
                func.min(Message.created_at),
            )
            .select_from(Message)
            .join(Conversation, col(Conversation.id) == col(Message.conversation_id))
            .join(ContactInbox, col(ContactInbox.id) == col(Conversation.contact_inbox_id))
            .where(
                col(Message.inbox_id).in_(inbox_ids),
                Message.message_type == MESSAGE_TYPE_OUTGOING,
                Message.status != MESSAGE_STATUS_FAILED,
                Message.created_at >= datetime.now(UTC) - _WINDOW,
                Message.additional_attributes.has_key("template_params"),  # type: ignore[attr-defined]
            )
        )
    ).one()
    return Capacity(limit=limit, used=int(used or 0), frees_at=oldest + _WINDOW if oldest else None)


async def daily_limit_estimate(
    session: AsyncSession, inbox: Inbox, *, recipients: int
) -> dict[str, int] | None:
    """For the campaign form: the portfolio's daily limit, what is left of
    it now and the days a send to ``recipients`` takes; None when there is
    no limit to respect. Only the stored reading: the form asks again on
    every change of audience, too often to call Meta."""
    capacity = await daily_capacity(session, inbox, read_now=False)
    if capacity is None:
        return None
    return {
        "limit": capacity.limit,
        "available": capacity.available,
        "days": capacity.days_for(recipients),
    }


async def sends_blocked(session: AsyncSession, inbox: Inbox) -> bool:
    """Whether Meta blocked sending from the inbox's number, per its last
    reading. A mass send waits meanwhile: with the payment method failing
    or the account restricted, every template would fail. It goes on once
    the hourly reading finds the block lifted."""
    channel = await _cloud_channel(session, inbox)
    health = (channel.provider_config or {}).get(HEALTH_KEY) if channel else None
    return isinstance(health, dict) and health.get("can_send") == "BLOCKED"


async def _cloud_channel(session: AsyncSession, inbox: Inbox) -> WhatsappChannel | None:
    """The inbox's WhatsApp Cloud number; None for any other inbox."""
    if inbox.channel_type != "Channel::Whatsapp" or inbox.channel_id is None:
        return None
    channel = await session.get(WhatsappChannel, inbox.channel_id)
    if channel is None or channel.provider != WHATSAPP_PROVIDER_CLOUD:
        return None
    return channel


async def _portfolio_inboxes(
    session: AsyncSession, channel: WhatsappChannel, inbox: Inbox, health: dict[str, Any]
) -> list[int]:
    """Inboxes whose numbers share the daily limit with ``channel``: the
    same business portfolio or, until Meta has told which one, the same
    WhatsApp account."""
    table = WhatsappChannel.__table__  # type: ignore[attr-defined]
    config = channel.provider_config or {}
    same = []
    if health.get("business_id"):
        same.append(
            table.c.provider_config[(HEALTH_KEY, "business_id")].astext
            == str(health["business_id"])
        )
    if config.get("business_account_id"):
        same.append(
            table.c.provider_config["business_account_id"].astext
            == str(config["business_account_id"])
        )
    if not same:
        return [inbox.id]  # type: ignore[list-item]
    rows = (
        await session.exec(
            select(Inbox.id).where(
                Inbox.channel_type == "Channel::Whatsapp",
                Inbox.channel_id == WhatsappChannel.id,
                WhatsappChannel.provider == WHATSAPP_PROVIDER_CLOUD,
                or_(*same),
            )
        )
    ).all()
    return [i for i in rows if i is not None] or [inbox.id]  # type: ignore[list-item]
