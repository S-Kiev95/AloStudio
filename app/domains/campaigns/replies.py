"""How many answer a campaign, and how many will answer the next (F18).

A reply is a message from the customer in the campaign's conversation
within ``REPLY_WINDOW_HOURS`` of the campaign message (failed sends don't
count as sent). CTC's first campaign (2026-12-01): 160 sent, 7 replied
(4 %), half of them within 4 hours, 6 of 7 the first day.

The estimate for a new campaign of the same inbox uses the campaigns whose
window has closed and that reached at least ``MIN_SENT``: from
``MIN_CAMPAIGNS`` of them, the pooled reply rate times the recipients, with
the lowest and highest campaign's rate as the range. Before that it says
how many campaigns it still needs.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Any

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.campaigns.models import (
    CAMPAIGN_STATUS_COMPLETED,
    CAMPAIGN_TYPE_ONE_OFF,
    Campaign,
)
from app.domains.conversations.models import (
    MESSAGE_STATUS_FAILED,
    MESSAGE_TYPE_INCOMING,
    Message,
)

REPLY_WINDOW_HOURS = 72
MIN_SENT = 20
MIN_CAMPAIGNS = 3


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


async def campaign_replies(
    session: AsyncSession, campaign: Campaign, now: datetime | None = None
) -> dict[str, Any]:
    """``{sent, replied, percent, median_minutes, first_day, complete}``:
    ``complete`` once the window closed for every message."""
    now = now or datetime.now(UTC)
    window = timedelta(hours=REPLY_WINDOW_HOURS)
    sends = (
        await session.exec(
            select(Message.conversation_id, Message.created_at).where(
                Message.account_id == campaign.account_id,
                Message.additional_attributes["campaign_id"].astext  # type: ignore[index]
                == str(campaign.id),
                Message.status != MESSAGE_STATUS_FAILED,
            )
        )
    ).all()
    sent_at: dict[int, datetime] = {}
    for conversation_id, created in sends:
        if created is None:
            continue
        at = _aware(created)
        if conversation_id not in sent_at or at < sent_at[conversation_id]:
            sent_at[conversation_id] = at
    waits: list[float] = []
    if sent_at:
        replies = (
            await session.exec(
                select(Message.conversation_id, Message.created_at).where(
                    col(Message.conversation_id).in_(list(sent_at)),
                    Message.message_type == MESSAGE_TYPE_INCOMING,
                    Message.created_at > min(sent_at.values()),
                )
            )
        ).all()
        first: dict[int, float] = {}
        for conversation_id, created in replies:
            delay = (_aware(created) - sent_at[conversation_id]).total_seconds() / 60
            if 0 < delay <= window.total_seconds() / 60:
                first[conversation_id] = min(first.get(conversation_id, delay), delay)
        waits = list(first.values())
    sent = len(sent_at)
    return {
        "sent": sent,
        "replied": len(waits),
        "percent": round(len(waits) / sent * 100, 1) if sent else 0.0,
        "median_minutes": round(median(waits)) if waits else None,
        "first_day": sum(1 for w in waits if w <= 24 * 60),
        "complete": bool(sent_at) and max(sent_at.values()) + window <= now,
    }


async def reply_estimate(
    session: AsyncSession,
    *,
    account_id: int,
    inbox_id: int,
    recipients: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    """``ready`` with ``{expected, low, high, percent, campaigns}``, or
    ``not_enough`` with ``{campaigns, needed}``."""
    now = now or datetime.now(UTC)
    campaigns = (
        await session.exec(
            select(Campaign).where(
                Campaign.account_id == account_id,
                Campaign.inbox_id == inbox_id,
                Campaign.campaign_type == CAMPAIGN_TYPE_ONE_OFF,
                Campaign.campaign_status == CAMPAIGN_STATUS_COMPLETED,
            )
        )
    ).all()
    measured = []
    for campaign in campaigns:
        result = await campaign_replies(session, campaign, now)
        if result["complete"] and result["sent"] >= MIN_SENT:
            measured.append(result)
    if len(measured) < MIN_CAMPAIGNS:
        return {"status": "not_enough", "campaigns": len(measured), "needed": MIN_CAMPAIGNS}
    sent = sum(m["sent"] for m in measured)
    replied = sum(m["replied"] for m in measured)
    rates = [m["replied"] / m["sent"] for m in measured]
    return {
        "status": "ready",
        "campaigns": len(measured),
        "percent": round(replied / sent * 100, 1),
        "expected": round(recipients * replied / sent),
        "low": round(recipients * min(rates)),
        "high": round(recipients * max(rates)),
    }


__all__ = ["campaign_replies", "reply_estimate"]
