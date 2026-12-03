"""Unusual days (F18): today's conversations against the hourly forecast.

Every scheduler tick, for each account whose hour-by-hour forecast is shown
(it beat repeating last week), the conversations since local midnight are
compared with what the forecast expected for the hours already gone:

- **spike**: well above the top of the band (a campaign that took off, a
  problem customers are writing about);
- **drop**: well below the bottom of a day that should be busy (a channel
  disconnected, a broken webhook).

Admins hear each direction once a day, in the bell (and by mail and push if
they turned the type on).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.conversations.models import Conversation
from app.domains.forecasts.models import METRIC_CONVERSATIONS_HOURLY, STATUS_READY, Forecast
from app.domains.forecasts.series import local_midnight

log = logging.getLogger(__name__)

SPIKE = "spike"
DROP = "drop"
# Compared once this many local hours of today are known.
MIN_HOURS = 3
# A spike: this many times the band's top, and at least this many more.
SPIKE_FACTOR = 1.5
SPIKE_MIN_EXTRA = 10
# A drop: at most this share of the band's bottom, on a day expected to
# bring at least this many conversations so far.
DROP_SHARE = 0.5
DROP_MIN_EXPECTED = 10


def judge(actual: int, low: float, mid: float, high: float) -> str | None:
    """Spike, drop or nothing for ``actual`` against the summed band."""
    if actual >= high * SPIKE_FACTOR and actual - high >= SPIKE_MIN_EXTRA:
        return SPIKE
    if mid >= DROP_MIN_EXPECTED and actual <= low * DROP_SHARE:
        return DROP
    return None


async def _today_so_far(
    session: AsyncSession, account_id: int, start: datetime, end: datetime
) -> int:
    return int(
        (
            await session.exec(
                select(func.count()).where(
                    Conversation.account_id == account_id,
                    col(Conversation.created_at) >= start,
                    col(Conversation.created_at) < end,
                )
            )
        ).one()
    )


async def _already_told(
    session: AsyncSession, account_id: int, day: str, direction: str, since: datetime
) -> bool:
    from app.domains.notifications.models import (
        NOTIFICATION_TYPE_CONVERSATION_VOLUME,
        Notification,
    )

    rows = (
        await session.exec(
            select(Notification.meta).where(
                Notification.account_id == account_id,
                Notification.notification_type == NOTIFICATION_TYPE_CONVERSATION_VOLUME,
                # Stored without a zone, in UTC.
                col(Notification.created_at) >= since.astimezone(UTC).replace(tzinfo=None),
            )
        )
    ).all()
    return any((m or {}).get("day") == day and (m or {}).get("direction") == direction for m in rows)


async def notify_volume_alerts(session: AsyncSession, now: datetime | None = None) -> list[int]:
    """Tell admins about a spike or a drop in today's conversations. Returns
    the notification ids; the caller commits and sends mail and push."""
    from app.domains.billing.service import plan_allows_forecasts
    from app.domains.forecasts.runner import forecasts_enabled
    from app.domains.forecasts.service import present
    from app.domains.notifications.models import NOTIFICATION_TYPE_CONVERSATION_VOLUME
    from app.domains.notifications.service import create_notification
    from app.domains.usage.limits import _admin_ids

    if not forecasts_enabled():
        return []
    now = now or datetime.now(UTC)
    ids: list[int] = []
    rows = (
        await session.exec(
            select(Forecast).where(
                Forecast.metric == METRIC_CONVERSATIONS_HOURLY, Forecast.subject == ""
            )
        )
    ).all()
    for row in rows:
        if present(row, now)["status"] != STATUS_READY:
            continue
        zone = ZoneInfo(row.timezone)
        local_now = now.astimezone(zone)
        day_start = local_midnight(local_now.date(), zone)
        until = local_now.replace(minute=0, second=0, microsecond=0)
        hours = [
            p
            for p in row.points
            if day_start.timestamp() <= p["t"] < until.timestamp()
        ]
        if len(hours) < MIN_HOURS:
            continue
        low = sum(p["p10"] for p in hours)
        mid = sum(p["p50"] for p in hours)
        high = sum(p["p90"] for p in hours)
        actual = await _today_so_far(session, row.account_id, day_start, until)
        direction = judge(actual, low, mid, high)
        if direction is None:
            continue
        day = local_now.date().isoformat()
        if await _already_told(session, row.account_id, day, direction, day_start):
            continue
        if not await plan_allows_forecasts(session, row.account_id):
            continue
        low_i, high_i = max(round(low), 0), max(round(high), 0)
        meta: dict[str, Any] = {
            "title": f"{actual} · {low_i}-{high_i} · {until:%H}:00",
            "direction": direction,
            "day": day,
            "actual": actual,
            "low": low_i,
            "high": high_i,
            "until": f"{until:%H}:00",
        }
        for user_id in await _admin_ids(session, row.account_id):
            notification = await create_notification(
                session,
                account_id=row.account_id,
                user_id=user_id,
                notification_type=NOTIFICATION_TYPE_CONVERSATION_VOLUME,
                primary_actor_type="Account",
                primary_actor_id=row.account_id,
                meta=meta,
            )
            assert notification.id is not None
            ids.append(notification.id)
        log.info(
            "forecasts.volume_alert account_id=%s direction=%s actual=%s band=%s-%s",
            row.account_id,
            direction,
            actual,
            low_i,
            high_i,
        )
    await session.flush()
    return ids


__all__ = ["DROP", "SPIKE", "judge", "notify_volume_alerts"]
