"""«Resumen en palabras» (F18): only the facts clear enough to say."""

from __future__ import annotations

from datetime import date

from app.domains.forecasts.summary import _hours, _trend, _weekdays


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
