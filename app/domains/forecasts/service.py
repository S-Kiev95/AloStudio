"""Computes and keeps each account's forecasts (the nightly job).

For every account with conversations: the conversations per day of up to
two years, and per hour of the last six weeks, predicted for the next two
weeks and the next week. Before showing a forecast it is tested on the
recent past (cut the history two weeks earlier, predict, compare with what
happened) against the baseline of repeating the same week before; only the
forecasts that beat it are shown. Too little history or too few
conversations: nothing is shown, and the panel says why.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import exists
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.accounts.models import ACCOUNT_STATUS_ACTIVE, Account
from app.domains.billing.service import plan_allows_forecasts
from app.domains.conversations.models import Conversation
from app.domains.forecasts.models import (
    METRIC_CONVERSATIONS_DAILY,
    METRIC_CONVERSATIONS_HOURLY,
    STATUS_BASELINE_BETTER,
    STATUS_LOW_VOLUME,
    STATUS_NOT_ENOUGH_HISTORY,
    STATUS_READY,
    STATUS_STALE,
    STEP_DAY,
    STEP_HOUR,
    Forecast,
)
from app.domains.forecasts.runner import ForecastUnavailable, Runner, run_timesfm
from app.domains.forecasts.series import (
    DAY_SEASON,
    HOUR_SEASON,
    account_timezone,
    backtest_origins,
    bucket_starts,
    daily_counts,
    first_conversation_day,
    hourly_counts,
    local_midnight,
    mean_absolute_error,
    seasonal_naive,
)

log = logging.getLogger(__name__)

MODEL_NAME = "timesfm-2.5-200m"
# Today (already a real bar in the panel) and the 14 days after it.
DAILY_HORIZON = 15
# How far ahead each test on the recent past looks.
DAILY_TEST_DAYS = 14
HOURLY_HORIZON = 7 * 24
# The plan: hide it with less than ~4 weeks of history.
MIN_HISTORY_DAYS = 28
DAILY_HISTORY_MAX_DAYS = 730
HOURLY_HISTORY_DAYS = 42
# Conversations in the last 28 days below which a forecast is noise: one
# every other day for the daily one, five a day for the hourly one.
MIN_RECENT_DAILY = 14
MIN_RECENT_HOURLY = 140
# Learn from at least three weeks of days, or two weeks of hours.
MIN_TRAIN_DAYS = 21
MIN_TRAIN_HOURS = 14 * 24
# Series per model run: each run loads the model (15 to 40 s).
BATCH_SERIES = 200
# A forecast older than this is not shown (the job stopped running).
STALE_AFTER = timedelta(days=3)


@dataclass
class _Plan:
    """One metric of one account: what to predict and how to test it."""

    account_id: int
    metric: str
    step: str
    zone: str
    first_day: Any  # date: the first predicted day (the day the job runs)
    history: list[float]
    horizon: int
    test_horizon: int
    season: int
    status: str | None = None  # decided without the model
    origins: list[int] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.account_id}:{self.metric}"

    def requests(self) -> list[dict[str, Any]]:
        if self.status is not None:
            return []
        out = [{"id": f"{self.key}:next", "values": self.history, "horizon": self.horizon}]
        for origin in self.origins:
            out.append(
                {
                    "id": f"{self.key}:test{origin}",
                    "values": self.history[:origin],
                    "horizon": self.test_horizon,
                }
            )
        return out


async def _plans_for(session: AsyncSession, account: Account, now: datetime) -> list[_Plan]:
    assert account.id is not None
    zone_name = await account_timezone(session, account)
    today = now.astimezone(ZoneInfo(zone_name)).date()
    yesterday = today - timedelta(days=1)
    first = await first_conversation_day(session, account.id, zone_name)
    if first is None:
        return []

    start = max(first, today - timedelta(days=DAILY_HISTORY_MAX_DAYS))
    daily = (
        await daily_counts(session, account.id, zone_name, start, yesterday)
        if start <= yesterday
        else []
    )
    recent = sum(daily[-28:])
    day_plan = _Plan(
        account_id=account.id,
        metric=METRIC_CONVERSATIONS_DAILY,
        step=STEP_DAY,
        zone=zone_name,
        first_day=today,
        history=daily,
        horizon=DAILY_HORIZON,
        test_horizon=DAILY_TEST_DAYS if len(daily) >= MIN_TRAIN_DAYS + DAILY_TEST_DAYS else 7,
        season=DAY_SEASON,
    )
    if len(daily) < MIN_HISTORY_DAYS:
        day_plan.status = STATUS_NOT_ENOUGH_HISTORY
    elif recent < MIN_RECENT_DAILY:
        day_plan.status = STATUS_LOW_VOLUME
    else:
        day_plan.origins = backtest_origins(len(daily), day_plan.test_horizon, MIN_TRAIN_DAYS)

    hour_start = max(first, today - timedelta(days=HOURLY_HISTORY_DAYS))
    hour_plan = _Plan(
        account_id=account.id,
        metric=METRIC_CONVERSATIONS_HOURLY,
        step=STEP_HOUR,
        zone=zone_name,
        first_day=today,
        history=[],
        horizon=HOURLY_HORIZON,
        test_horizon=HOURLY_HORIZON,
        season=HOUR_SEASON,
    )
    if len(daily) < MIN_HISTORY_DAYS:
        hour_plan.status = STATUS_NOT_ENOUGH_HISTORY
    elif recent < MIN_RECENT_HOURLY:
        hour_plan.status = STATUS_LOW_VOLUME
    else:
        hour_plan.history = await hourly_counts(
            session, account.id, zone_name, hour_start, yesterday
        )
        hour_plan.origins = backtest_origins(
            len(hour_plan.history), HOURLY_HORIZON, MIN_TRAIN_HOURS
        )
    return [day_plan, hour_plan]


def _evaluate(
    plan: _Plan, results: dict[str, dict[str, list[float]]]
) -> tuple[str, float | None, float | None]:
    """The status and the two errors on the recent past."""
    if plan.status is not None:
        return plan.status, None, None
    model_errors: list[float] = []
    baseline_errors: list[float] = []
    for origin in plan.origins:
        predicted = results.get(f"{plan.key}:test{origin}")
        if predicted is None:
            continue
        actual = plan.history[origin : origin + plan.test_horizon]
        model_errors.append(mean_absolute_error(predicted["p50"], actual))
        baseline = seasonal_naive(plan.history[:origin], len(actual), plan.season)
        baseline_errors.append(mean_absolute_error(baseline, actual))
    if not model_errors:
        return STATUS_NOT_ENOUGH_HISTORY, None, None
    model_error = sum(model_errors) / len(model_errors)
    baseline_error = sum(baseline_errors) / len(baseline_errors)
    status = STATUS_READY if model_error < baseline_error else STATUS_BASELINE_BETTER
    return status, round(model_error, 3), round(baseline_error, 3)


def _points(plan: _Plan, predicted: dict[str, list[float]] | None) -> list[dict[str, float]]:
    if predicted is None:
        return []
    starts = bucket_starts(
        plan.first_day, plan.zone, plan.horizon, 24 if plan.step == STEP_DAY else 1
    )
    return [
        {
            "t": starts[i],
            "p10": round(predicted["p10"][i], 2),
            "p50": round(predicted["p50"][i], 2),
            "p90": round(predicted["p90"][i], 2),
        }
        for i in range(min(len(starts), len(predicted["p50"])))
    ]


async def _store(
    session: AsyncSession,
    plan: _Plan,
    results: dict[str, dict[str, list[float]]],
    computed_at: datetime,
) -> str:
    status, model_error, baseline_error = _evaluate(plan, results)
    row = (
        await session.exec(
            select(Forecast).where(
                Forecast.account_id == plan.account_id, Forecast.metric == plan.metric
            )
        )
    ).first() or Forecast(account_id=plan.account_id, metric=plan.metric)
    row.status = status
    row.step = plan.step
    row.timezone = plan.zone
    row.points = _points(plan, results.get(f"{plan.key}:next"))
    row.history_points = len(plan.history)
    row.model_error = model_error
    row.baseline_error = baseline_error
    row.model = MODEL_NAME if plan.requests() else None
    row.computed_at = computed_at
    session.add(row)
    return status


async def _accounts(session: AsyncSession, account_ids: list[int] | None) -> list[Account]:
    has_conversations = exists().where(Conversation.account_id == Account.id)
    stmt = select(Account).where(Account.status == ACCOUNT_STATUS_ACTIVE, has_conversations)
    if account_ids:
        stmt = stmt.where(Account.id.in_(account_ids))  # type: ignore[union-attr]
    return list((await session.exec(stmt.order_by(Account.id))).all())


async def compute_all(
    session: AsyncSession,
    *,
    account_ids: list[int] | None = None,
    runner: Runner = run_timesfm,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Predict every account (or only ``account_ids``) and keep the result.
    Commits after each model run, so a failure keeps what was done."""
    now = now or datetime.now(UTC)
    statuses: Counter[str] = Counter()
    pending: list[_Plan] = []

    async def flush() -> None:
        requests = [r for plan in pending for r in plan.requests()]
        results = await runner(requests) if requests else {}
        for plan in pending:
            statuses[await _store(session, plan, results, now)] += 1
        await session.commit()
        pending.clear()

    accounts = await _accounts(session, account_ids)
    try:
        for account in accounts:
            assert account.id is not None
            if not await plan_allows_forecasts(session, account.id):
                statuses["plan"] += 1
                continue
            pending.extend(await _plans_for(session, account, now))
            if sum(len(p.requests()) for p in pending) >= BATCH_SERIES:
                await flush()
        await flush()
    except ForecastUnavailable as exc:
        log.warning("forecasts.unavailable %s", exc)
        await session.rollback()
        return {"accounts": len(accounts), "error": str(exc), **dict(statuses)}
    log.info("forecasts.computed accounts=%s %s", len(accounts), dict(statuses))
    return {"accounts": len(accounts), **dict(statuses)}


def present(row: Forecast, now: datetime | None = None) -> dict[str, Any]:
    """What the panel gets: the buckets from the start of today on, only for
    a forecast that beat the baseline and is recent."""
    now = now or datetime.now(UTC)
    status = row.status
    if status == STATUS_READY and now - row.computed_at > STALE_AFTER:
        status = STATUS_STALE
    zone = ZoneInfo(row.timezone)
    today_start = local_midnight(now.astimezone(zone).date(), zone).timestamp()
    points = [p for p in row.points if p["t"] >= today_start] if status == STATUS_READY else []
    return {
        "metric": row.metric,
        "status": status,
        "step": row.step,
        "timezone": row.timezone,
        "computed_at": row.computed_at.isoformat(),
        "history_points": row.history_points,
        "min_history_days": MIN_HISTORY_DAYS,
        "model_error": row.model_error,
        "baseline_error": row.baseline_error,
        "points": points,
    }
