"""F18 — the pure parts of the forecasts: the baseline, the error, where
to test, the buckets' times, which forecast is shown and when it expires."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.domains.forecasts.models import (
    METRIC_CONVERSATIONS_DAILY,
    STATUS_BASELINE_BETTER,
    STATUS_LOW_VOLUME,
    STATUS_READY,
    STATUS_STALE,
    STEP_DAY,
    Forecast,
)
from app.domains.forecasts.series import (
    backtest_origins,
    bucket_starts,
    mean_absolute_error,
    seasonal_naive,
    valid_zone,
)
from app.domains.forecasts.service import _evaluate, _Plan, present


def test_the_baseline_repeats_the_week_before():
    history = [float(i) for i in range(10)]  # last week: 3..9
    assert seasonal_naive(history, 9, 7) == [3, 4, 5, 6, 7, 8, 9, 3, 4]
    assert seasonal_naive([], 3, 7) == [0.0, 0.0, 0.0]


def test_mean_absolute_error():
    assert mean_absolute_error([1, 2, 3], [1, 4, 0]) == (0 + 2 + 3) / 3
    assert mean_absolute_error([], []) == 0.0


def test_backtest_keeps_enough_to_learn_from():
    assert backtest_origins(60, 14, 21) == [46, 32]
    assert backtest_origins(35, 14, 21) == [21]
    assert backtest_origins(30, 14, 21) == []


def test_buckets_start_at_local_midnight_and_hour():
    days = bucket_starts(date(2026, 7, 20), "America/Montevideo", 2, 24)
    # Midnight in Uruguay (UTC-3) is 03:00 UTC.
    assert days == [
        int(datetime(2026, 7, 20, 3, tzinfo=UTC).timestamp()),
        int(datetime(2026, 7, 21, 3, tzinfo=UTC).timestamp()),
    ]
    hours = bucket_starts(date(2026, 7, 20), "America/Montevideo", 26, 1)
    assert hours[1] - hours[0] == 3600
    assert hours[24] == days[1]


def test_only_real_zones():
    assert valid_zone("America/Montevideo")
    assert not valid_zone("Montevideo, Uruguay")
    assert not valid_zone(None)


def _plan(history: list[float], origins: list[int], test_horizon: int = 7) -> _Plan:
    return _Plan(
        account_id=1,
        metric=METRIC_CONVERSATIONS_DAILY,
        step=STEP_DAY,
        zone="UTC",
        first_day=date(2026, 7, 20),
        history=history,
        horizon=14,
        test_horizon=test_horizon,
        season=7,
        origins=origins,
    )


def test_shown_only_when_it_beats_the_baseline():
    # Steady 2 a day, with a spike in the week the baseline repeats.
    history = [2.0] * 28
    history[18] = 9.0
    plan = _plan(history, origins=[21])
    good = {"1:conversations_daily:test21": {"p10": [1] * 7, "p50": [2] * 7, "p90": [3] * 7}}
    status, model_error, baseline_error = _evaluate(plan, good)
    assert status == STATUS_READY
    assert model_error == 0 and baseline_error == 1.0

    bad = {"1:conversations_daily:test21": {"p10": [5] * 7, "p50": [6] * 7, "p90": [7] * 7}}
    status, model_error, baseline_error = _evaluate(plan, bad)
    assert status == STATUS_BASELINE_BETTER
    assert model_error == 4.0


def test_a_status_decided_before_the_model_stays():
    plan = _plan([1.0] * 28, origins=[])
    plan.status = STATUS_LOW_VOLUME
    assert _evaluate(plan, {}) == (STATUS_LOW_VOLUME, None, None)
    assert plan.requests() == []


def _row(status: str, computed_at: datetime, points: list[dict]) -> Forecast:
    return Forecast(
        account_id=1,
        metric=METRIC_CONVERSATIONS_DAILY,
        status=status,
        step=STEP_DAY,
        timezone="UTC",
        points=points,
        history_points=40,
        model_error=1.0,
        baseline_error=2.0,
        model="timesfm-2.5-200m",
        computed_at=computed_at,
    )


def test_the_panel_gets_today_on_and_nothing_stale():
    now = datetime(2026, 7, 22, 15, tzinfo=UTC)
    midnight = datetime(2026, 7, 22, tzinfo=UTC)
    points = [
        {"t": int((midnight + timedelta(days=d)).timestamp()), "p10": 1, "p50": 2, "p90": 3}
        for d in range(-2, 3)
    ]
    shown = present(_row(STATUS_READY, now - timedelta(hours=12), points), now)
    assert shown["status"] == STATUS_READY
    assert [p["t"] for p in shown["points"]] == [p["t"] for p in points[2:]]

    old = present(_row(STATUS_READY, now - timedelta(days=4), points), now)
    assert old["status"] == STATUS_STALE and old["points"] == []

    worse = present(_row(STATUS_BASELINE_BETTER, now, points), now)
    assert worse["points"] == []
