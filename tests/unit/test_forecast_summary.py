"""«Resumen en palabras» (F18): only the facts clear enough to say."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.domains.forecasts.summary import (
    _first_reply,
    _hours,
    _next_week,
    _tomorrow,
    _trend,
    _weekdays,
    _weekend,
)


def test_a_week_is_compared_with_the_one_before_only_when_it_changed_enough():
    assert _trend([0] * 7 + [8] * 7) is None  # nothing the week before
    assert _trend([2] * 7 + [3] * 7) == {"kind": "trend", "change": 50, "last": 21, "prev": 14}
    assert _trend([3] * 7 + [2] * 7)["change"] == -33
    assert _trend([10] * 7 + [11] * 7) is None  # +10 %: not news
    assert _trend([1] * 7 + [5] * 7) is None  # 7 the week before: too few


def test_a_weekday_is_named_when_it_stands_out():
    monday = date(2026, 11, 2)
    # Four weeks: 2 a day, Sundays 6, Saturdays 0.
    daily = [6.0 if d % 7 == 6 else 0.0 if d % 7 == 5 else 2.0 for d in range(28)]
    facts = _weekdays(daily, monday)
    busiest = next(f for f in facts if f["kind"] == "busiest_weekday")
    quietest = next(f for f in facts if f["kind"] == "quietest_weekday")
    assert busiest["weekday"] == 6 and busiest["percent"] == 162  # 6 against 2.29 a day
    assert quietest["weekday"] == 5 and quietest["percent"] == 100
    assert _weekdays([2.0] * 28, monday) == []


def test_three_hours_in_a_row_are_named_when_they_bring_a_third():
    day = [0.0] * 24
    day[10], day[11], day[12], day[18] = 5, 5, 4, 6
    fact = _hours(day * 7)
    assert fact == {"kind": "busiest_hours", "from": 10, "to": 13, "percent": 70}
    assert _hours([1.0] * 24) is None
    # Across midnight.
    night = [0.0] * 24
    night[23], night[0], night[1] = 4, 4, 4
    assert _hours(night)["from"] == 23 and _hours(night)["to"] == 2


def _waits(office: list[float], after: list[float]) -> list[tuple[datetime, float]]:
    # 2026-11-30 is a Monday: 10:00 is office hours, Saturday 22:00 is not.
    monday = datetime(2026, 11, 30, 10, tzinfo=UTC)
    saturday = datetime(2026, 12, 5, 22, tzinfo=UTC)
    return [(monday, m) for m in office] + [(saturday, m) for m in after]


def test_the_first_reply_wait_needs_enough_replied_conversations():
    assert _first_reply(_waits([30] * 10, [600] * 9)) is None


def test_the_first_reply_wait_is_split_when_after_hours_wait_much_longer():
    fact = _first_reply(_waits([30] * 12, [600] * 12))
    assert fact == {
        "kind": "first_reply",
        "minutes": 315,
        "count": 24,
        "office": 30,
        "after": 600,
        "from": 9,
        "to": 18,
    }


def test_the_first_reply_wait_is_not_split_when_both_are_alike():
    fact = _first_reply(_waits([60] * 12, [80] * 12))
    assert fact == {"kind": "first_reply", "minutes": 70, "count": 24}


_ZONE = ZoneInfo("America/Montevideo")


def _days(first: date, values: list[tuple[float, float, float]]) -> list[dict[str, float]]:
    out = []
    for i, (low, mid, high) in enumerate(values):
        start = datetime.combine(first + timedelta(days=i), datetime.min.time(), tzinfo=_ZONE)
        out.append({"t": start.timestamp(), "p10": low, "p50": mid, "p90": high})
    return out


def _hours_of(day: date, by_hour: list[float]) -> list[dict[str, float]]:
    out = []
    for hour, mid in enumerate(by_hour):
        start = datetime.combine(day, datetime.min.time(), tzinfo=_ZONE) + timedelta(hours=hour)
        out.append({"t": start.timestamp(), "p10": 0, "p50": mid, "p90": mid * 2})
    return out


# Thursday 2026-12-03.
_THURSDAY = date(2026, 12, 3)


def test_tomorrow_is_said_with_its_busiest_hours_when_they_are_clear():
    daily = _days(_THURSDAY, [(5, 8, 12), (6, 10, 15)])
    busy = [0.0] * 24
    busy[10] = busy[11] = busy[12] = 2.0
    busy[16] = 4.0
    hourly = _hours_of(_THURSDAY + timedelta(days=1), busy)
    assert _tomorrow(daily, hourly, _ZONE, _THURSDAY) == {
        "kind": "tomorrow",
        "low": 6,
        "expected": 10,
        "high": 15,
        "from": 10,
        "to": 13,
    }
    # Hours of a third of a conversation each: no peak worth saying.
    flat = _hours_of(_THURSDAY + timedelta(days=1), [0.3] * 24)
    assert "from" not in _tomorrow(daily, flat, _ZONE, _THURSDAY)


def test_tomorrow_is_not_said_when_its_range_is_too_wide_or_too_small():
    assert _tomorrow(_days(_THURSDAY, [(5, 8, 12), (1, 10, 20)]), [], _ZONE, _THURSDAY) is None
    assert _tomorrow(_days(_THURSDAY, [(5, 8, 12), (1.5, 2, 3)]), [], _ZONE, _THURSDAY) is None


def test_the_weekend_is_said_from_wednesday_to_friday():
    # Thursday, Friday, Saturday, Sunday.
    daily = _days(_THURSDAY, [(5, 8, 12), (5, 8, 12), (3, 5, 8), (2, 4, 7)])
    assert _weekend(daily, _ZONE, _THURSDAY) == {
        "kind": "weekend",
        "low": 5,
        "expected": 9,
        "high": 15,
    }
    monday = _THURSDAY - timedelta(days=3)
    assert _weekend(_days(monday, [(3, 5, 8)] * 7), _ZONE, monday) is None
    # 0 to 13 is not worth saying (staging, 2026-12-03).
    wide = _days(_THURSDAY, [(5, 8, 12), (5, 8, 12), (1.4, 3.5, 6.8), (0.8, 3.1, 6.6)])
    assert _weekend(wide, _ZONE, _THURSDAY) is None


def test_the_next_week_keeps_its_rule():
    week = _days(_THURSDAY, [(4, 6, 9)] * 7)
    assert _next_week(week, _ZONE, _THURSDAY, 40) == {
        "kind": "next_week",
        "low": 28,
        "expected": 42,
        "high": 63,
        "last": 40,
    }
    assert _next_week(week[:6], _ZONE, _THURSDAY, 40) is None
