"""The series the model predicts, and how good a prediction is.

Pure helpers (filling the gaps, the baseline, the error) plus the queries
that count an account's conversations per local day and hour: the ones a
customer wrote in that day or hour, new or not. Counting only new ones
missed the replies to a mass send, which come back into old conversations
(CTC, 2026-12-01: 2 new, 25 with a customer writing). Days and
hours are the account's own (its time zone), complete ones only: the day
the job runs is the first one predicted.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Date
from sqlalchemy import func as sa_func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.accounts.models import Account
from app.domains.conversations.models import MESSAGE_TYPE_INCOMING, Conversation, Message
from app.domains.inboxes.models import Inbox
from app.domains.publishing.models import ChannelMetricSnapshot
from app.domains.usage.models import KIND_AI, KIND_WHATSAPP, UsageRecord, WhatsappCostDay

DAY_SEASON = 7
HOUR_SEASON = 7 * 24


def valid_zone(name: Any) -> bool:
    if not isinstance(name, str) or not name:
        return False
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


async def account_timezone(session: AsyncSession, account: Account) -> str:
    """The account's own zone if it set one; else the one most of its inboxes
    use (working hours); else the installation's (``FORECAST_DEFAULT_TIMEZONE``)."""
    own = (account.custom_attributes or {}).get("timezone")
    if valid_zone(own):
        return str(own)
    rows = (
        await session.exec(
            select(Inbox.timezone, sa_func.count())
            .where(Inbox.account_id == account.id)
            .group_by(Inbox.timezone)
            .order_by(sa_func.count().desc())
        )
    ).all()
    for name, _count in rows:
        if name and name != "UTC" and valid_zone(name):
            return str(name)
    default = get_settings().forecast_default_timezone
    return default if valid_zone(default) else "UTC"


def local_midnight(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time(), tzinfo=zone)


def seasonal_naive(history: list[float], horizon: int, season: int) -> list[float]:
    """The baseline: repeat the last full season (the same week before)."""
    last = history[-season:]
    if not last:
        return [0.0] * horizon
    return [last[i % len(last)] for i in range(horizon)]


def mean_absolute_error(predicted: list[float], actual: list[float]) -> float:
    pairs = list(zip(predicted, actual, strict=False))
    if not pairs:
        return 0.0
    return sum(abs(p - a) for p, a in pairs) / len(pairs)


def backtest_origins(length: int, horizon: int, min_train: int, folds: int = 2) -> list[int]:
    """Where to cut the history to test on the recent past: the last
    ``horizon`` buckets, and the ``horizon`` before them while at least
    ``min_train`` buckets stay to learn from."""
    origins = [length - horizon * (k + 1) for k in range(folds)]
    return [o for o in origins if o >= min_train]


async def first_conversation_day(
    session: AsyncSession, account_id: int, zone_name: str
) -> date | None:
    first = (
        await session.exec(
            select(sa_func.min(Conversation.created_at)).where(
                Conversation.account_id == account_id
            )
        )
    ).one()
    if first is None:
        return None
    return first.astimezone(ZoneInfo(zone_name)).date()


def _customer_messages(account_id: int) -> list[Any]:
    return [
        Message.account_id == account_id,
        Message.message_type == MESSAGE_TYPE_INCOMING,
    ]


async def customer_conversations_between(
    session: AsyncSession, account_id: int, start: datetime, end: datetime
) -> int:
    """Conversations a customer wrote in between ``start`` and ``end``."""
    return int(
        (
            await session.exec(
                select(sa_func.count(sa_func.distinct(Message.conversation_id))).where(
                    *_customer_messages(account_id),
                    Message.created_at >= start,
                    Message.created_at < end,
                )
            )
        ).one()
    )


async def daily_counts(
    session: AsyncSession, account_id: int, zone_name: str, start: date, end: date
) -> list[float]:
    """Conversations a customer wrote in, per local day, ``start`` to ``end``
    inclusive, zero on the days without any."""
    zone = ZoneInfo(zone_name)
    local_day = sa_func.cast(sa_func.timezone(zone_name, Message.created_at), Date)
    rows = (
        await session.exec(
            select(local_day, sa_func.count(sa_func.distinct(Message.conversation_id)))
            .where(
                *_customer_messages(account_id),
                Message.created_at >= local_midnight(start, zone),
                Message.created_at < local_midnight(end + timedelta(days=1), zone),
            )
            .group_by(local_day)
        )
    ).all()
    by_day = {row[0]: int(row[1]) for row in rows}
    days = (end - start).days + 1
    return [float(by_day.get(start + timedelta(days=i), 0)) for i in range(max(days, 0))]


async def hourly_counts(
    session: AsyncSession, account_id: int, zone_name: str, start: date, end: date
) -> list[float]:
    """Conversations a customer wrote in, per local hour, from ``start``
    00:00 to ``end`` 23:00 inclusive (24 per day; a daylight-saving change
    reads as a missing or doubled hour, which a week-long pattern absorbs)."""
    zone = ZoneInfo(zone_name)
    local = sa_func.timezone(zone_name, Message.created_at)
    local_hour = sa_func.date_trunc("hour", local)
    rows = (
        await session.exec(
            select(local_hour, sa_func.count(sa_func.distinct(Message.conversation_id)))
            .where(
                *_customer_messages(account_id),
                Message.created_at >= local_midnight(start, zone),
                Message.created_at < local_midnight(end + timedelta(days=1), zone),
            )
            .group_by(local_hour)
        )
    ).all()
    by_hour = {row[0].replace(tzinfo=None): int(row[1]) for row in rows}
    out: list[float] = []
    day = start
    while day <= end:
        for hour in range(24):
            out.append(float(by_hour.get(datetime.combine(day, time(hour)), 0)))
        day += timedelta(days=1)
    return out


async def channel_snapshots(
    session: AsyncSession, channel_id: int, start: date, end: date
) -> list[tuple[date, dict[str, Any]]]:
    """A social network channel's daily figures, ``start`` to ``end``."""
    rows = (
        await session.exec(
            select(ChannelMetricSnapshot.date, ChannelMetricSnapshot.metrics)
            .where(
                ChannelMetricSnapshot.channel_id == channel_id,
                ChannelMetricSnapshot.date >= start,
                ChannelMetricSnapshot.date <= end,
            )
            .order_by(ChannelMetricSnapshot.date)  # type: ignore[arg-type]
        )
    ).all()
    return [(row[0], row[1] or {}) for row in rows]


class ChannelSeries(NamedTuple):
    """One daily figure of a channel: from ``start``, the values; the days
    missing in its last four weeks; and how many days before ``end`` the
    network last reported it."""

    start: date | None
    values: list[float]
    missing_recent: int
    silent_days: int


def channel_series(
    snapshots: list[tuple[date, dict[str, Any]]],
    key: str,
    end: date,
    max_trailing_fill: int = 2,
) -> ChannelSeries:
    """One figure per day from the first day the network reported ``key``.

    A day without a value inside the series (the snapshot job didn't run)
    repeats the day before, so a gap doesn't read as a day with nobody. At
    the end, up to ``max_trailing_fill`` days the network is late with are
    filled the same way, so the series reaches ``end``; a channel silent for
    longer (disconnected, say) stops at its last real day instead of
    repeating it for days."""
    known = {
        day: float(metrics[key])
        for day, metrics in snapshots
        if isinstance(metrics.get(key), int | float) and not isinstance(metrics.get(key), bool)
    }
    if not known:
        return ChannelSeries(None, [], 0, 0)
    start = min(known)
    last_reported = max(known)
    silent_days = max((end - last_reported).days, 0)
    stop = end if silent_days <= max_trailing_fill else last_reported
    values: list[float] = []
    missing_recent = 0
    last = 0.0
    day = start
    while day <= stop:
        if day in known:
            last = known[day]
        elif (stop - day).days < 28:
            missing_recent += 1
        values.append(last)
        day += timedelta(days=1)
    return ChannelSeries(start, values, missing_recent, silent_days)


async def spend_days(
    session: AsyncSession, account_id: int, kind: str
) -> tuple[date | None, date | None]:
    """The first and last day with spend of ``kind`` (UTC days). WhatsApp's
    are the days Meta reported (it reports a day or two late)."""
    if kind == KIND_WHATSAPP:
        row = (
            await session.exec(
                select(sa_func.min(WhatsappCostDay.day), sa_func.max(WhatsappCostDay.day)).where(
                    WhatsappCostDay.account_id == account_id
                )
            )
        ).one()
        return row[0], row[1]
    utc_day = sa_func.cast(sa_func.timezone("UTC", UsageRecord.occurred_at), Date)
    row = (
        await session.exec(
            select(sa_func.min(utc_day), sa_func.max(utc_day)).where(
                UsageRecord.account_id == account_id,
                UsageRecord.kind == KIND_AI,
                UsageRecord.cost.is_not(None),  # type: ignore[union-attr]
            )
        )
    ).one()
    return row[0], row[1]


async def daily_spend(
    session: AsyncSession, account_id: int, kind: str, start: date, end: date
) -> list[float]:
    """What ``kind`` cost each UTC day, ``start`` to ``end``, zero on the days
    without any: Meta's own figures for WhatsApp, the priced calls for AI."""
    if kind == KIND_WHATSAPP:
        rows = (
            await session.exec(
                select(WhatsappCostDay.day, sa_func.sum(WhatsappCostDay.cost))
                .where(
                    WhatsappCostDay.account_id == account_id,
                    WhatsappCostDay.day >= start,
                    WhatsappCostDay.day <= end,
                )
                .group_by(WhatsappCostDay.day)
            )
        ).all()
    else:
        utc_day = sa_func.cast(sa_func.timezone("UTC", UsageRecord.occurred_at), Date)
        rows = (
            await session.exec(
                select(utc_day, sa_func.sum(UsageRecord.cost))
                .where(
                    UsageRecord.account_id == account_id,
                    UsageRecord.kind == KIND_AI,
                    UsageRecord.cost.is_not(None),  # type: ignore[union-attr]
                    UsageRecord.occurred_at >= datetime.combine(start, time(), tzinfo=UTC),
                    UsageRecord.occurred_at
                    < datetime.combine(end + timedelta(days=1), time(), tzinfo=UTC),
                )
                .group_by(utc_day)
            )
        ).all()
    by_day = {row[0]: float(row[1] or 0) for row in rows}
    days = (end - start).days + 1
    return [by_day.get(start + timedelta(days=i), 0.0) for i in range(max(days, 0))]


def bucket_starts(first_day: date, zone_name: str, count: int, step_hours: int) -> list[int]:
    """Unix seconds of each predicted bucket's local start, from ``first_day``
    00:00: days (``step_hours=24``) or hours (``1``)."""
    zone = ZoneInfo(zone_name)
    out: list[int] = []
    for i in range(count):
        if step_hours == 24:
            start = local_midnight(first_day + timedelta(days=i), zone)
        else:
            day = first_day + timedelta(days=i // 24)
            start = datetime.combine(day, time(i % 24), tzinfo=zone)
        out.append(int(start.astimezone(UTC).timestamp()))
    return out
