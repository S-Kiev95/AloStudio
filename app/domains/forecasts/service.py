"""Computes and keeps each account's forecasts (the nightly job).

For every account: the conversations per day of up to two years, and per
hour of the last six weeks, predicted for the next two weeks and the next
week; and each social network channel's daily reach, views, accounts
engaged and follows, for the next two weeks. Before showing a forecast it
is tested on the recent past (cut the history two weeks earlier, predict,
compare with what happened) against the baseline of repeating the same week
before; only the forecasts that beat it are shown. Too little history or too
little activity: nothing is shown, and the panel says why.

Every night each daily forecast also writes down what it predicts for the
next day; once that day is known, the accuracy over the last four weeks
(how often the real value fell inside the band, and the errors) goes with
the forecast to the panel.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import exists, or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.accounts.models import ACCOUNT_STATUS_ACTIVE, Account
from app.domains.billing.service import plan_allows_forecasts
from app.domains.conversations.models import Conversation
from app.domains.forecasts.models import (
    CHANNEL_METRIC_PREFIX,
    CHANNEL_SERIES_KEYS,
    METRIC_CONVERSATIONS_DAILY,
    METRIC_CONVERSATIONS_HOURLY,
    STATUS_BASELINE_BETTER,
    STATUS_LOW_VOLUME,
    STATUS_NO_RECENT_DATA,
    STATUS_NOT_ENOUGH_HISTORY,
    STATUS_READY,
    STATUS_STALE,
    STEP_DAY,
    STEP_HOUR,
    Forecast,
    spend_metric,
)
from app.domains.forecasts.runner import (
    ForecastUnavailable,
    Runner,
    forecasts_enabled,
    run_timesfm,
)
from app.domains.forecasts.series import (
    DAY_SEASON,
    HOUR_SEASON,
    account_timezone,
    backtest_origins,
    bucket_starts,
    channel_series,
    channel_snapshots,
    daily_counts,
    daily_spend,
    first_conversation_day,
    hourly_counts,
    local_midnight,
    mean_absolute_error,
    seasonal_naive,
    spend_days,
)
from app.domains.publishing.adapters import figures_apart
from app.domains.publishing.models import ChannelMetricSnapshot, PublishingChannel
from app.domains.usage.models import KIND_AI, KIND_WHATSAPP, UsageRecord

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
# Activity in the last 28 days below which a forecast is noise: one a day
# every other day for the daily ones, five a day for the hourly one.
MIN_RECENT_DAILY = 14
MIN_RECENT_HOURLY = 140
# Learn from at least three weeks of days, or two weeks of hours.
MIN_TRAIN_DAYS = 21
MIN_TRAIN_HOURS = 14 * 24
# Series per model run: each run loads the model (15 to 40 s).
BATCH_SERIES = 200
# A forecast older than this is not shown (the job stopped running).
STALE_AFTER = timedelta(days=3)
# Networks report a day's figures a day or two later: the last two days are
# not known yet, and a channel's forecast starts on the first of them.
NETWORK_LAG_DAYS = 2
# Days more a network may be late before its channel counts as silent.
NETWORK_LATE_DAYS = 2
# A channel that missed more days than this in the last four weeks (the
# snapshot job didn't run) is not predicted: the gaps would be guesses.
MAX_MISSING_RECENT = 7
# What the track keeps, the window of the accuracy, and the known days it
# needs before the panel shows it.
TRACK_KEEP_DAYS = 45
ACCURACY_WINDOW_DAYS = 28
MIN_ACCURACY_DAYS = 7
# Spend (F6): what is predicted, and how many of the last 28 days need any.
SPEND_KINDS = (KIND_WHATSAPP, KIND_AI)
MIN_ACTIVE_SPEND_DAYS = 7


@dataclass
class _Plan:
    """One metric of one account (or channel): what to predict and how to
    test it."""

    account_id: int
    metric: str
    step: str
    zone: str
    first_day: date  # the first predicted day
    history: list[float]
    horizon: int
    test_horizon: int
    season: int
    subject: str = ""
    history_start: date | None = None  # the day of ``history[0]`` (daily)
    status: str | None = None  # decided without the model
    origins: list[int] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.account_id}:{self.metric}:{self.subject}"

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


def _decide_daily(plan: _Plan, *, min_active_days: int | None = None) -> None:
    """Too little history or activity, or where to test it. Activity is a
    total in the last 28 days (conversations, a channel's figures) or, with
    ``min_active_days``, how many of them had any (money: a few cents a day
    is activity)."""
    length = len(plan.history)
    plan.test_horizon = DAILY_TEST_DAYS if length >= MIN_TRAIN_DAYS + DAILY_TEST_DAYS else 7
    recent = plan.history[-28:]
    quiet = (
        sum(1 for v in recent if v > 0) < min_active_days
        if min_active_days is not None
        else sum(recent) < MIN_RECENT_DAILY
    )
    if length < MIN_HISTORY_DAYS:
        plan.status = STATUS_NOT_ENOUGH_HISTORY
    elif quiet:
        plan.status = STATUS_LOW_VOLUME
    else:
        plan.origins = backtest_origins(length, plan.test_horizon, MIN_TRAIN_DAYS)


async def _conversation_plans(
    session: AsyncSession, account: Account, now: datetime
) -> list[_Plan]:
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
    day_plan = _Plan(
        account_id=account.id,
        metric=METRIC_CONVERSATIONS_DAILY,
        step=STEP_DAY,
        zone=zone_name,
        first_day=today,
        history=daily,
        horizon=DAILY_HORIZON,
        test_horizon=7,
        season=DAY_SEASON,
        history_start=start,
    )
    _decide_daily(day_plan)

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
    elif sum(daily[-28:]) < MIN_RECENT_HOURLY:
        hour_plan.status = STATUS_LOW_VOLUME
    else:
        hour_start = max(first, today - timedelta(days=HOURLY_HISTORY_DAYS))
        hour_plan.history = await hourly_counts(
            session, account.id, zone_name, hour_start, yesterday
        )
        hour_plan.origins = backtest_origins(
            len(hour_plan.history), HOURLY_HORIZON, MIN_TRAIN_HOURS
        )
    return [day_plan, hour_plan]


async def _channel_plans(session: AsyncSession, account_id: int, now: datetime) -> list[_Plan]:
    """Each social network channel's daily figures, where the network lets us
    predict them. Their days are the ones the analytics chart shows (UTC),
    and the last two are not known yet."""
    today = now.astimezone(UTC).date()
    last_known = today - timedelta(days=NETWORK_LAG_DAYS)
    channels = (
        await session.exec(
            select(PublishingChannel)
            .where(PublishingChannel.account_id == account_id)
            .order_by(PublishingChannel.id)  # type: ignore[arg-type]
        )
    ).all()
    plans: list[_Plan] = []
    for channel in channels:
        assert channel.id is not None
        if figures_apart(channel.network):
            continue
        snapshots = await channel_snapshots(
            session, channel.id, last_known - timedelta(days=DAILY_HISTORY_MAX_DAYS), last_known
        )
        if not snapshots:
            continue
        for key in CHANNEL_SERIES_KEYS:
            series = channel_series(snapshots, key, last_known, NETWORK_LATE_DAYS)
            if series.start is None:
                continue
            plan = _Plan(
                account_id=account_id,
                metric=CHANNEL_METRIC_PREFIX + key,
                subject=str(channel.id),
                step=STEP_DAY,
                zone="UTC",
                first_day=last_known + timedelta(days=1),
                history=series.values,
                # From the first unknown day to 14 days after today.
                horizon=DAILY_HORIZON + NETWORK_LAG_DAYS - 1,
                test_horizon=7,
                season=DAY_SEASON,
                history_start=series.start,
            )
            if series.silent_days > NETWORK_LATE_DAYS:
                # Stopped reporting (disconnected, say): its last days would
                # be guesses, and so would a forecast.
                plan.status = STATUS_NO_RECENT_DATA
            else:
                _decide_daily(plan)
                if plan.status is None and series.missing_recent > MAX_MISSING_RECENT:
                    plan.status = STATUS_NOT_ENOUGH_HISTORY
                    plan.origins = []
            plans.append(plan)
    return plans


def month_end(day: date) -> date:
    first_next = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
    return first_next - timedelta(days=1)


async def _spend_plans(session: AsyncSession, account_id: int, now: datetime) -> list[_Plan]:
    """What WhatsApp and AI cost a day (F6), from the first day not known to
    the end of the month (at least two weeks), for the projection against
    the cap. UTC days; WhatsApp's last known day is Meta's last report."""
    today = now.astimezone(UTC).date()
    plans: list[_Plan] = []
    for kind in SPEND_KINDS:
        first, last_reported = await spend_days(session, account_id, kind)
        if first is None or last_reported is None:
            continue
        last_known = today - timedelta(days=1)
        if kind == KIND_WHATSAPP:
            last_known = min(last_known, last_reported)
        start = max(first, last_known - timedelta(days=DAILY_HISTORY_MAX_DAYS))
        history = (
            await daily_spend(session, account_id, kind, start, last_known)
            if start <= last_known
            else []
        )
        first_day = last_known + timedelta(days=1)
        plan = _Plan(
            account_id=account_id,
            metric=spend_metric(kind),
            step=STEP_DAY,
            zone="UTC",
            first_day=first_day,
            history=history,
            horizon=max(DAILY_HORIZON, (month_end(today) - first_day).days + 1),
            test_horizon=7,
            season=DAY_SEASON,
            history_start=start,
        )
        _decide_daily(plan, min_active_days=MIN_ACTIVE_SPEND_DAYS)
        plans.append(plan)
    return plans


async def _plans_for(session: AsyncSession, account: Account, now: datetime) -> list[_Plan]:
    assert account.id is not None
    return [
        *await _conversation_plans(session, account, now),
        *await _channel_plans(session, account.id, now),
        *await _spend_plans(session, account.id, now),
    ]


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


def _day(key: str) -> date | None:
    try:
        return date.fromisoformat(key)
    except ValueError:
        return None


def _baseline_for(plan: _Plan, day: date) -> float | None:
    """What repeating the week before says for ``day``, if the history has it."""
    if plan.history_start is None:
        return None
    index = (day - timedelta(days=7) - plan.history_start).days
    return plan.history[index] if 0 <= index < len(plan.history) else None


def tracked(
    plan: _Plan, previous: dict[str, Any], predicted: dict[str, list[float]] | None
) -> dict[str, Any]:
    """The track with tonight's forecast for the day after the first
    predicted one (tomorrow, for conversations), and without old days."""
    oldest = plan.first_day - timedelta(days=TRACK_KEEP_DAYS)
    track = {k: v for k, v in previous.items() if (d := _day(k)) is not None and d >= oldest}
    if predicted is not None and len(predicted["p50"]) > 1:
        target = plan.first_day + timedelta(days=1)
        track[target.isoformat()] = {
            "p10": round(predicted["p10"][1], 2),
            "p50": round(predicted["p50"][1], 2),
            "p90": round(predicted["p90"][1], 2),
            "base": _baseline_for(plan, target),
        }
    return track


def accuracy_of(plan: _Plan, track: dict[str, Any]) -> dict[str, Any] | None:
    """How the forecasts of the track did on the days already known, over the
    last four weeks: inside the band (whole numbers around it, as the panel
    shows it), and the mean absolute error of the forecast and the baseline."""
    if plan.history_start is None or not plan.history:
        return None
    last_known = plan.history_start + timedelta(days=len(plan.history) - 1)
    since = last_known - timedelta(days=ACCURACY_WINDOW_DAYS - 1)
    days = in_band = baseline_days = 0
    model_total = baseline_total = 0.0
    for key, record in track.items():
        day = _day(key)
        if day is None or not since <= day <= last_known:
            continue
        actual = plan.history[(day - plan.history_start).days]
        days += 1
        if math.floor(record["p10"]) <= actual <= math.ceil(record["p90"]):
            in_band += 1
        model_total += abs(record["p50"] - actual)
        if record.get("base") is not None:
            baseline_total += abs(record["base"] - actual)
            baseline_days += 1
    if not days:
        return None
    return {
        "days": days,
        "in_band": in_band,
        "model_error": round(model_total / days, 2),
        "baseline_error": round(baseline_total / baseline_days, 2) if baseline_days else None,
    }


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
                Forecast.account_id == plan.account_id,
                Forecast.metric == plan.metric,
                Forecast.subject == plan.subject,
            )
        )
    ).first() or Forecast(account_id=plan.account_id, metric=plan.metric, subject=plan.subject)
    predicted = results.get(f"{plan.key}:next")
    row.status = status
    row.step = plan.step
    row.timezone = plan.zone
    row.points = _points(plan, predicted)
    row.history_points = len(plan.history)
    row.model_error = model_error
    row.baseline_error = baseline_error
    row.model = MODEL_NAME if plan.requests() else None
    if plan.step == STEP_DAY:
        row.track = tracked(plan, row.track or {}, predicted)
        row.accuracy = accuracy_of(plan, row.track)
    row.computed_at = computed_at
    session.add(row)
    return status


async def _accounts(session: AsyncSession, account_ids: list[int] | None) -> list[Account]:
    has_conversations = exists().where(Conversation.account_id == Account.id)
    has_channel_days = exists().where(ChannelMetricSnapshot.account_id == Account.id)
    has_spend = exists().where(UsageRecord.account_id == Account.id)
    stmt = select(Account).where(
        Account.status == ACCOUNT_STATUS_ACTIVE, or_(has_conversations, has_channel_days, has_spend)
    )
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
    """What the panel gets: the buckets not known yet (from today on; from
    yesterday on for a social network, which reports a day late), only for a
    forecast that beat the baseline and is recent, and how it did."""
    now = now or datetime.now(UTC)
    status = row.status
    if status == STATUS_READY and now - row.computed_at > STALE_AFTER:
        status = STATUS_STALE
    zone = ZoneInfo(row.timezone)
    first_unknown = now.astimezone(zone).date()
    if row.subject:
        first_unknown -= timedelta(days=NETWORK_LAG_DAYS - 1)
    elif row.metric.startswith("spend_"):
        # Meta reports WhatsApp's cost a day or two late.
        first_unknown -= timedelta(days=NETWORK_LAG_DAYS)
    cutoff = local_midnight(first_unknown, zone).timestamp()
    points = [p for p in row.points if p["t"] >= cutoff] if status == STATUS_READY else []
    accuracy = row.accuracy if row.accuracy and row.accuracy["days"] >= MIN_ACCURACY_DAYS else None
    return {
        "metric": row.metric,
        "subject": row.subject,
        "status": status,
        "step": row.step,
        "timezone": row.timezone,
        "computed_at": row.computed_at.isoformat(),
        "history_points": row.history_points,
        "min_history_days": MIN_HISTORY_DAYS,
        "model_error": row.model_error,
        "baseline_error": row.baseline_error,
        "accuracy": accuracy,
        "points": points,
    }


async def spend_projection(
    session: AsyncSession, account_id: int, kind: str, row: Forecast, now: datetime | None = None
) -> dict[str, Any]:
    """Where the month's spend of ``kind`` is heading: what was spent so far
    (as the Costs page counts it) plus what the forecast expects for each day
    left, and the day it would reach the cap. The range adds up the days'
    low and high ends, so it is wider than one in eight out of ten."""
    from app.domains.usage.limits import get_limit, month_spend

    now = now or datetime.now(UTC)
    shown = present(row, now)
    if shown["status"] != STATUS_READY:
        return {"status": shown["status"]}
    today = now.astimezone(UTC).date()
    end = month_end(today)
    left = [p for p in row.points if today < datetime.fromtimestamp(p["t"], UTC).date() <= end]
    spent = float(await month_spend(session, account_id, kind))
    limit = await get_limit(session, account_id, kind)
    cap = float(limit.monthly_limit) if limit is not None and limit.monthly_limit > 0 else None
    cap_day: str | None = None
    if cap is not None and spent < cap:
        running = spent
        for p in left:
            running += p["p50"]
            if running >= cap:
                cap_day = datetime.fromtimestamp(p["t"], UTC).date().isoformat()
                break
    return {
        "status": STATUS_READY,
        "spent": round(spent, 4),
        "projected": round(spent + sum(p["p50"] for p in left), 4),
        "low": round(spent + sum(p["p10"] for p in left), 4),
        "high": round(spent + sum(p["p90"] for p in left), 4),
        "cap": cap,
        "cap_day": cap_day,
        "month_end": end.isoformat(),
        "days_left": len(left),
        "accuracy": shown["accuracy"],
    }


async def notify_spend_forecasts(session: AsyncSession, now: datetime | None = None) -> list[int]:
    """Tell each account's admins, once a month, when the forecast says the
    month's spend reaches a cap before the month ends (F18). Quiet once the
    spend itself is at 80 %: the cap's own alert speaks from there. Returns
    the notification ids; the caller commits and sends mail and push."""
    from app.domains.billing.service import ai_amount
    from app.domains.notifications.models import NOTIFICATION_TYPE_USAGE_LIMIT
    from app.domains.notifications.service import create_notification
    from app.domains.usage.limits import ALERT_LEVELS, _admin_ids
    from app.domains.usage.models import UsageLimit

    if not forecasts_enabled():
        return []
    now = now or datetime.now(UTC)
    month = now.strftime("%Y-%m")
    ids: list[int] = []
    caps = (
        await session.exec(
            select(UsageLimit).where(
                UsageLimit.monthly_limit > 0,
                or_(
                    UsageLimit.forecast_notified_month.is_(None),  # type: ignore[union-attr]
                    UsageLimit.forecast_notified_month != month,
                ),
            )
        )
    ).all()
    for cap in caps:
        if cap.kind not in SPEND_KINDS or not await plan_allows_forecasts(session, cap.account_id):
            continue
        row = (
            await session.exec(
                select(Forecast).where(
                    Forecast.account_id == cap.account_id,
                    Forecast.metric == spend_metric(cap.kind),
                    Forecast.subject == "",
                )
            )
        ).first()
        if row is None:
            continue
        seen = await spend_projection(session, cap.account_id, cap.kind, row, now)
        if seen.get("status") != STATUS_READY or not seen.get("cap_day"):
            continue
        if seen["spent"] >= float(cap.monthly_limit) * min(ALERT_LEVELS) / 100:
            continue
        label = "WhatsApp" if cap.kind == KIND_WHATSAPP else "IA / AI"
        amount = "{:.2f}".format if cap.kind == KIND_WHATSAPP else ai_amount
        title = (
            f"{label}: ~{amount(seen['projected'])} / {amount(float(cap.monthly_limit))} "
            f"→ {seen['cap_day']}"
        )
        for user_id in await _admin_ids(session, cap.account_id):
            notification = await create_notification(
                session,
                account_id=cap.account_id,
                user_id=user_id,
                notification_type=NOTIFICATION_TYPE_USAGE_LIMIT,
                primary_actor_type="UsageLimit",
                primary_actor_id=cap.id,  # type: ignore[arg-type]
                meta={
                    "title": title,
                    "kind": cap.kind,
                    "source": "forecast",
                    "cap_day": seen["cap_day"],
                    "projected": seen["projected"],
                },
            )
            assert notification.id is not None
            ids.append(notification.id)
        cap.forecast_notified_month = month
        session.add(cap)
    await session.flush()
    return ids
