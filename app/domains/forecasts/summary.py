"""The account's conversations in a few sentences (F18, «resumen en palabras»).

Plain arithmetic over the last four weeks, in the account's time zone; the
panel turns each fact into a sentence in the reader's language. A fact is
only kept when it is clear enough to be worth saying (a weekday a quarter
busier than the rest, three hours that bring a third of the day…), and the
next week's range only when the forecast is shown (it beat the baseline).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.accounts.models import Account
from app.domains.conversations.models import Conversation
from app.domains.forecasts.models import (
    METRIC_CONVERSATIONS_DAILY,
    METRIC_CONVERSATIONS_HOURLY,
    STATUS_READY,
    Forecast,
)
from app.domains.forecasts.series import (
    account_timezone,
    daily_counts,
    first_conversation_day,
    hourly_counts,
    local_midnight,
)

WINDOW_DAYS = 28
MIN_DAYS = 14
MIN_CONVERSATIONS = 30
# Worth saying: a week this much busier or quieter than the one before (with
# at least ``TREND_MIN`` the week before)…
TREND_MIN_CHANGE = 15
TREND_MIN = 10
# …a weekday this much above or below a usual day (seen at least twice)…
WEEKDAY_BUSY = 1.25
WEEKDAY_QUIET = 0.6
# …and three hours in a row that bring at least this share of the day.
HOURS_WINDOW = 3
HOURS_MIN_SHARE = 0.3
# The next week is said only when its range is narrow enough to help: the
# low end at least this share of the expected (CTC, 2026-12-03: «0 to 64»).
NEXT_WEEK_MIN_LOW_SHARE = 0.5
# Tomorrow is said with at least this many expected; its busiest three
# hours when they bring this many (staging, 2026-12-03: a peak of 0.9 from
# hours of 0.3 each is not worth saying). The weekend, from Wednesday to
# Friday, with at least this many.
TOMORROW_MIN_EXPECTED = 3
PEAK_MIN_EXPECTED = 3
WEEKEND_MIN_EXPECTED = 5
WEEKEND_TOLD_ON = (2, 3, 4)
# How long a first reply from a person takes, from this many replied
# conversations; split into office hours (Monday to Friday, 9 to 18) and the
# rest when each side has ``WAIT_MIN_SIDE`` and the rest waits this much more
# (CTC, 2026-12-03: about 4 h in office hours, 10 h outside).
WAIT_MIN_REPLIES = 20
WAIT_MIN_SIDE = 10
WAIT_SPLIT_FACTOR = 1.5
OFFICE_FROM, OFFICE_TO = 9, 18


def _trend(daily: list[float]) -> dict[str, Any] | None:
    last, prev = sum(daily[-7:]), sum(daily[-14:-7])
    if prev < TREND_MIN:
        return None
    change = round((last - prev) / prev * 100)
    if abs(change) < TREND_MIN_CHANGE:
        return None
    return {"kind": "trend", "change": change, "last": int(last), "prev": int(prev)}


def _weekdays(daily: list[float], start: date) -> list[dict[str, Any]]:
    sums = [0.0] * 7
    seen = [0] * 7
    for i, count in enumerate(daily):
        weekday = (start + timedelta(days=i)).weekday()
        sums[weekday] += count
        seen[weekday] += 1
    usual = sum(daily) / len(daily)
    means = {d: sums[d] / seen[d] for d in range(7) if seen[d] >= 2}
    if not means or usual <= 0:
        return []
    out: list[dict[str, Any]] = []
    busiest = max(means, key=lambda d: means[d])
    if means[busiest] >= usual * WEEKDAY_BUSY:
        out.append(
            {
                "kind": "busiest_weekday",
                "weekday": busiest,
                "percent": round((means[busiest] / usual - 1) * 100),
            }
        )
    quietest = min(means, key=lambda d: means[d])
    if quietest != busiest and means[quietest] <= usual * WEEKDAY_QUIET:
        out.append(
            {
                "kind": "quietest_weekday",
                "weekday": quietest,
                "percent": round((1 - means[quietest] / usual) * 100),
            }
        )
    return out


def _hours(hourly: list[float]) -> dict[str, Any] | None:
    by_hour = [0.0] * 24
    for i, count in enumerate(hourly):
        by_hour[i % 24] += count
    total = sum(by_hour)
    if total <= 0:
        return None
    best = max(range(24), key=lambda h: sum(by_hour[(h + k) % 24] for k in range(HOURS_WINDOW)))
    share = sum(by_hour[(best + k) % 24] for k in range(HOURS_WINDOW)) / total
    if share < HOURS_MIN_SHARE:
        return None
    return {
        "kind": "busiest_hours",
        "from": best,
        "to": (best + HOURS_WINDOW) % 24,
        "percent": round(share * 100),
    }


def _in_office(local: datetime) -> bool:
    return local.weekday() < 5 and OFFICE_FROM <= local.hour < OFFICE_TO


def _first_reply(waits: list[tuple[datetime, float]]) -> dict[str, Any] | None:
    """``waits``: (local time the conversation came in, minutes to the first
    reply from a person)."""
    if len(waits) < WAIT_MIN_REPLIES:
        return None
    fact: dict[str, Any] = {
        "kind": "first_reply",
        "minutes": round(median(m for _, m in waits)),
        "count": len(waits),
    }
    office = [m for at, m in waits if _in_office(at)]
    after = [m for at, m in waits if not _in_office(at)]
    if len(office) >= WAIT_MIN_SIDE and len(after) >= WAIT_MIN_SIDE:
        office_mid, after_mid = median(office), median(after)
        if after_mid >= max(office_mid, 1) * WAIT_SPLIT_FACTOR:
            fact |= {
                "office": round(office_mid),
                "after": round(after_mid),
                "from": OFFICE_FROM,
                "to": OFFICE_TO,
            }
    return fact


async def _waits(
    session: AsyncSession, account_id: int, zone: ZoneInfo, start: date, end: date
) -> list[tuple[datetime, float]]:
    rows = (
        await session.exec(
            select(Conversation.created_at, Conversation.first_reply_created_at).where(
                Conversation.account_id == account_id,
                col(Conversation.created_at) >= local_midnight(start, zone),
                col(Conversation.created_at) < local_midnight(end, zone),
                col(Conversation.first_reply_created_at).is_not(None),
            )
        )
    ).all()
    out: list[tuple[datetime, float]] = []
    for created, replied in rows:
        if created is None or replied is None:
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        if replied.tzinfo is None:
            replied = replied.replace(tzinfo=UTC)
        minutes = (replied - created).total_seconds() / 60
        if minutes >= 0:
            out.append((created.astimezone(zone), minutes))
    return out


def _between(
    points: list[dict[str, Any]], zone: ZoneInfo, first: date, days: int
) -> list[dict[str, Any]]:
    start = local_midnight(first, zone).timestamp()
    end = local_midnight(first + timedelta(days=days), zone).timestamp()
    return [p for p in points if start <= p["t"] < end]


def _band(points: list[dict[str, Any]], min_expected: float) -> dict[str, int] | None:
    """The summed range, when it says something: enough expected and a low
    end at least ``NEXT_WEEK_MIN_LOW_SHARE`` of it."""
    low, mid = sum(p["p10"] for p in points), sum(p["p50"] for p in points)
    if mid < max(min_expected, 1e-9) or low < mid * NEXT_WEEK_MIN_LOW_SHARE:
        return None
    return {"low": round(low), "expected": round(mid), "high": round(sum(p["p90"] for p in points))}


def _next_week(
    daily: list[dict[str, Any]], zone: ZoneInfo, today: date, last: float
) -> dict[str, Any] | None:
    week = _between(daily, zone, today, 7)
    if len(week) < 7 or not (band := _band(week, 0)):
        return None
    return {"kind": "next_week", **band, "last": int(last)}


def _tomorrow(
    daily: list[dict[str, Any]], hourly: list[dict[str, Any]], zone: ZoneInfo, today: date
) -> dict[str, Any] | None:
    """Tomorrow's range and, when the hour-by-hour forecast is shown and
    clear, its busiest three hours."""
    day = _between(daily, zone, today + timedelta(days=1), 1)
    if len(day) != 1 or not (band := _band(day, TOMORROW_MIN_EXPECTED)):
        return None
    fact: dict[str, Any] = {"kind": "tomorrow", **band}
    hours = _between(hourly, zone, today + timedelta(days=1), 1)
    if len(hours) == 24:
        by_hour = [0.0] * 24
        for p in hours:
            by_hour[datetime.fromtimestamp(p["t"], zone).hour] += p["p50"]
        total = sum(by_hour)
        best = max(range(24 - HOURS_WINDOW + 1), key=lambda h: sum(by_hour[h : h + HOURS_WINDOW]))
        peak = sum(by_hour[best : best + HOURS_WINDOW])
        if peak >= PEAK_MIN_EXPECTED and peak >= total * HOURS_MIN_SHARE:
            fact |= {"from": best, "to": best + HOURS_WINDOW}
    return fact


def _weekend(daily: list[dict[str, Any]], zone: ZoneInfo, today: date) -> dict[str, Any] | None:
    """Saturday and Sunday, said from Wednesday to Friday."""
    if today.weekday() not in WEEKEND_TOLD_ON:
        return None
    saturday = today + timedelta(days=5 - today.weekday())
    days = _between(daily, zone, saturday, 2)
    if len(days) != 2 or not (band := _band(days, WEEKEND_MIN_EXPECTED)):
        return None
    return {"kind": "weekend", **band}


async def _ahead(
    session: AsyncSession, account_id: int, zone: ZoneInfo, today: date, last: float, now: datetime
) -> list[dict[str, Any]]:
    """What the shown forecasts say about tomorrow, the weekend and the
    week ahead."""
    from app.domains.forecasts.runner import forecasts_enabled
    from app.domains.forecasts.service import present

    if not forecasts_enabled():
        return []
    rows = (
        await session.exec(
            select(Forecast).where(
                Forecast.account_id == account_id,
                col(Forecast.metric).in_((METRIC_CONVERSATIONS_DAILY, METRIC_CONVERSATIONS_HOURLY)),
                Forecast.subject == "",
            )
        )
    ).all()
    points: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        shown = present(row, now)
        if shown["status"] == STATUS_READY:
            points[row.metric] = shown["points"]
    daily = points.get(METRIC_CONVERSATIONS_DAILY)
    if not daily:
        return []
    hourly = points.get(METRIC_CONVERSATIONS_HOURLY, [])
    facts = [
        _tomorrow(daily, hourly, zone, today),
        _weekend(daily, zone, today),
        _next_week(daily, zone, today, last),
    ]
    return [f for f in facts if f]


async def summary(
    session: AsyncSession, account: Account, now: datetime | None = None
) -> dict[str, Any]:
    """``{status, days, timezone, facts}``: ``ready`` with the facts worth
    saying, or ``not_enough_history`` / ``low_volume`` with none."""
    from app.domains.billing.service import plan_allows_forecasts

    assert account.id is not None
    now = now or datetime.now(UTC)
    zone_name = await account_timezone(session, account)
    zone = ZoneInfo(zone_name)
    today = now.astimezone(zone).date()
    yesterday = today - timedelta(days=1)
    first = await first_conversation_day(session, account.id, zone_name)
    start = max(first or today, today - timedelta(days=WINDOW_DAYS))
    days = (yesterday - start).days + 1
    base: dict[str, Any] = {"days": max(days, 0), "timezone": zone_name, "facts": []}
    if first is None or days < MIN_DAYS:
        return {**base, "status": "not_enough_history", "min_days": MIN_DAYS}
    daily = await daily_counts(session, account.id, zone_name, start, yesterday)
    if sum(daily) < MIN_CONVERSATIONS:
        return {**base, "status": "low_volume"}
    hourly = await hourly_counts(session, account.id, zone_name, start, yesterday)
    facts: list[dict[str, Any]] = []
    if trend := _trend(daily):
        facts.append(trend)
    facts.extend(_weekdays(daily, start))
    if hours := _hours(hourly):
        facts.append(hours)
    if wait := _first_reply(await _waits(session, account.id, zone, start, today)):
        facts.append(wait)
    if await plan_allows_forecasts(session, account.id):
        facts.extend(await _ahead(session, account.id, zone, today, sum(daily[-7:]), now))
    return {**base, "status": "ready", "facts": facts}


__all__ = ["summary"]
