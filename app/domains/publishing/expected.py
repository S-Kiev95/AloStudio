"""How a new post usually does on a channel (F18, etapa 9).

The figures of the posts AloStudio published are too few to say anything
(CTC: 9 in a month), so each channel keeps its whole recent history as the
network lists it, published from here or not (:class:`ChannelPost`):

* Once a day (with the channel snapshot) the adapter lists the posts of the
  last :data:`HISTORY_DAYS` days, and the posts already
  :data:`SETTLED_AFTER` old get their lifetime figures read once more (by
  then most of a post's reach is in). At most :data:`METRICS_PER_RUN` per
  channel and day, so a first import of a busy account takes a few days
  instead of hitting the network's rate limit.
* The editor asks :func:`expected` for the kind it is composing (image,
  carousel, reel…): the middle half of what those posts got (p25–p75) and
  the median. With fewer than :data:`MIN_POSTS` of that kind it uses all
  kinds and says so; with fewer than that overall, it says how many it
  has instead of a number.

No model: with a few dozen posts a channel, the spread of its own past is
the honest answer. Only networks whose adapter lists posts (Instagram for
now) take part.
"""

from __future__ import annotations

import logging
import statistics
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.publishing.adapters import adapter_for_network
from app.domains.publishing.models import (
    CHANNEL_STATUS_ACTIVE,
    ChannelPost,
    PublishingChannel,
)

log = logging.getLogger(__name__)

HISTORY_DAYS = 180
SETTLED_AFTER = timedelta(days=7)
METRICS_PER_RUN = 60
MIN_POSTS = 8
KINDS = ("image", "carousel", "reel", "video")
# What the editor shows, in this order, when the network reports it.
FIGURES = ("reach", "views", "interactions")


def _needs_figures(post: ChannelPost, now: datetime) -> bool:
    settled_at = post.published_at + SETTLED_AFTER
    if now < settled_at:
        return False
    return post.metrics_updated_at is None or post.metrics_updated_at < settled_at


async def sync_channel(
    session: AsyncSession, channel: PublishingChannel, *, now: datetime | None = None
) -> tuple[int, int]:
    """List the channel's recent posts and read the figures of the settled
    ones. Returns ``(posts listed, figures read)``; ``(0, 0)`` when the
    network can't list posts. The caller commits."""
    now = now or datetime.now(UTC)
    adapter = adapter_for_network(channel.network)
    if adapter is None:
        return 0, 0
    listed = await adapter.list_recent_posts(
        session, channel, since=now - timedelta(days=HISTORY_DAYS)
    )
    if not listed:
        return 0, 0
    for post in listed:
        await session.exec(  # type: ignore[call-overload]
            pg_insert(ChannelPost)
            .values(
                account_id=channel.account_id,
                channel_id=channel.id,
                external_id=post.external_id,
                kind=post.kind,
                published_at=post.published_at,
            )
            .on_conflict_do_update(
                constraint="uniq_publishing_channel_posts_external",
                set_={"kind": post.kind, "published_at": post.published_at},
            )
        )
    await session.flush()

    by_id = {p.external_id: p for p in listed}
    rows = (
        await session.exec(
            select(ChannelPost)
            .where(
                ChannelPost.channel_id == channel.id,
                col(ChannelPost.external_id).in_(list(by_id)),
            )
            .order_by(col(ChannelPost.published_at).desc())
        )
    ).all()
    read = 0
    for row in rows:
        if read >= METRICS_PER_RUN:
            break
        if not _needs_figures(row, now):
            continue
        result = await adapter.fetch_external_metrics(session, channel, by_id[row.external_id])
        if result is None or not result.ok:
            if result is not None and result.error_message:
                log.info(
                    "publishing.history.metrics_unavailable channel_id=%s reason=%s",
                    channel.id,
                    result.error_message,
                )
            # A token or permission problem fails every post the same way.
            break
        row.metrics = dict(result.metrics)
        row.metrics_updated_at = now
        session.add(row)
        read += 1
    await session.flush()
    return len(listed), read


async def sync_all(session: AsyncSession, *, now: datetime | None = None) -> int:
    """:func:`sync_channel` for every active channel, each committed on its
    own. Returns how many channels listed posts."""
    channel_ids = (
        await session.exec(
            select(PublishingChannel.id)
            .where(PublishingChannel.status == CHANNEL_STATUS_ACTIVE)
            .order_by(col(PublishingChannel.id))
        )
    ).all()
    synced = 0
    for channel_id in channel_ids:
        try:
            channel = await session.get(PublishingChannel, channel_id)
            if channel is None:
                continue
            listed, read = await sync_channel(session, channel, now=now)
            await session.commit()
            if listed:
                synced += 1
                log.info(
                    "publishing.history.synced channel_id=%s posts=%s figures=%s",
                    channel_id,
                    listed,
                    read,
                )
        except Exception:
            # One channel must not sink the rest.
            await session.rollback()
            log.exception("publishing.history.channel_failed channel_id=%s", channel_id)
    return synced


def _spread(values: list[int]) -> dict[str, int]:
    low, mid, high = statistics.quantiles(values, n=4, method="inclusive")
    return {"low": round(low), "mid": round(mid), "high": round(high)}


async def expected(
    session: AsyncSession,
    channel: PublishingChannel,
    *,
    kind: str | None,
    zone: ZoneInfo | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """What a new post of ``kind`` usually gets on the channel.

    ``{"ready": true, "posts": n, "same_kind": bool, "since": iso,
    "figures": {"reach": {"low", "mid", "high"}, …}}``, or
    ``{"ready": false, "posts": n, "needed": MIN_POSTS}``; either with
    ``hours`` (:func:`best_hours`) when ``zone`` is given.
    """
    now = now or datetime.now(UTC)
    rows = (
        await session.exec(
            select(ChannelPost).where(
                ChannelPost.channel_id == channel.id,
                col(ChannelPost.published_at) >= now - timedelta(days=HISTORY_DAYS),
                col(ChannelPost.metrics_updated_at).is_not(None),
            )
        )
    ).all()
    measured = [r for r in rows if r.metrics]
    hours = best_hours(measured, zone) if zone is not None else None
    same = [r for r in measured if r.kind == kind]
    use, same_kind = (same, True) if len(same) >= MIN_POSTS else (measured, False)
    if len(use) < MIN_POSTS:
        return {"ready": False, "posts": len(measured), "needed": MIN_POSTS, "hours": hours}
    figures: dict[str, dict[str, int]] = {}
    for key in FIGURES:
        values = [int(r.metrics[key]) for r in use if isinstance(r.metrics.get(key), int)]
        if len(values) >= MIN_POSTS:
            figures[key] = _spread(values)
    if not figures:
        return {"ready": False, "posts": len(measured), "needed": MIN_POSTS, "hours": hours}
    return {
        "ready": True,
        "posts": len(use),
        "same_kind": same_kind,
        "since": min(r.published_at for r in use).date().isoformat(),
        "figures": figures,
        "hours": hours,
    }


# ---------------------------------------------------------------------------
# The best time of day to post
# ---------------------------------------------------------------------------
# Day parts in the account's zone, ``[from, to)`` hours.
SLOTS: tuple[tuple[str, int, int], ...] = (
    ("madrugada", 0, 7),
    ("manana", 7, 12),
    ("mediodia", 12, 15),
    ("tarde", 15, 19),
    ("noche", 19, 24),
)
HOURS_MIN_POSTS = 20
SLOT_MIN_POSTS = 5
# A day part is worth mentioning from this far off the channel's usual.
NOTABLE_LIFT = 20


def _slot_of(hour: int) -> str:
    return next(key for key, start, end in SLOTS if start <= hour < end)


def best_hours(posts: list[ChannelPost], zone: ZoneInfo) -> dict[str, Any]:
    """How the reach of each day part compares with the channel's usual.

    Each post's reach is taken against the channel's median (so a big and a
    small account read alike), and a day part's lift is the median of its
    posts: ``+40`` means its posts usually reach 40 % more. Only day parts
    with :data:`SLOT_MIN_POSTS` posts count; ``best`` is the highest one when
    it is :data:`NOTABLE_LIFT` or more above. It says when posts did better,
    not why (reels at night, say, would read as a good night).
    """
    measured = [p for p in posts if isinstance(p.metrics.get("reach"), int)]
    usual = statistics.median([p.metrics["reach"] for p in measured]) if measured else 0
    if len(measured) < HOURS_MIN_POSTS or usual <= 0:
        return {"ready": False, "posts": len(measured), "needed": HOURS_MIN_POSTS}
    by_slot: dict[str, list[float]] = {}
    for p in measured:
        slot = _slot_of(p.published_at.astimezone(zone).hour)
        by_slot.setdefault(slot, []).append(p.metrics["reach"] / usual)
    slots = [
        {
            "key": key,
            "from": start,
            "to": end,
            "posts": len(by_slot[key]),
            "lift": round((statistics.median(by_slot[key]) - 1) * 100),
        }
        for key, start, end in SLOTS
        if len(by_slot.get(key, [])) >= SLOT_MIN_POSTS
    ]
    top = max(slots, key=lambda s: s["lift"], default=None)
    return {
        "ready": True,
        "posts": len(measured),
        "timezone": zone.key,
        "slots": slots,
        "best": top["key"] if top and top["lift"] >= NOTABLE_LIFT else None,
    }


__all__ = [
    "HISTORY_DAYS",
    "KINDS",
    "MIN_POSTS",
    "best_hours",
    "expected",
    "sync_all",
    "sync_channel",
]
