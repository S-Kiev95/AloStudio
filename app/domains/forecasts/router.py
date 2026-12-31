"""``GET /api/v1/accounts/{id}/forecasts`` — the account's predictions (F18).

Any member of the account: they are totals, like the reports. ``enabled``
is false when the server has no model installed or the plan doesn't
include forecasts; the panel then shows only the past.

``forecasts`` are the account's own (its conversations), by metric;
``channels`` each social network channel's, by channel id and figure
(``reach``, ``views``, ``accounts_engaged``, ``follows``), none for a
network whose rules don't allow it (``figures_apart``); ``spend``, for
administrators only (like the Costs page), where the month's WhatsApp and
AI spend is heading against its cap.

The daily conversations forecast carries ``actual``: what it counts
(conversations a customer wrote in) on each of the last ``ACTUAL_DAYS``
local days, today included, so the chart under its band shows the same.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.domains.billing.service import plan_allows_forecasts
from app.domains.forecasts.models import (
    CHANNEL_METRIC_PREFIX,
    METRIC_CONVERSATIONS_DAILY,
    Forecast,
    spend_metric,
)
from app.domains.forecasts.runner import forecasts_enabled
from app.domains.forecasts.series import daily_counts
from app.domains.forecasts.service import SPEND_KINDS, present, spend_projection

ACTUAL_DAYS = 92

router = APIRouter(prefix="/api/v1/accounts/{account_id}/forecasts", tags=["forecasts"])


@router.get("")
async def account_forecasts(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    if not forecasts_enabled() or not await plan_allows_forecasts(session, ctx.account.id):
        return {"enabled": False, "forecasts": {}, "channels": {}, "spend": {}}
    rows = (await session.exec(select(Forecast).where(Forecast.account_id == ctx.account.id))).all()
    spend_metrics = {spend_metric(kind): kind for kind in SPEND_KINDS}
    forecasts: dict[str, Any] = {}
    channels: dict[str, dict[str, Any]] = {}
    spend: dict[str, Any] = {}
    for row in rows:
        if row.subject:
            figure = row.metric.removeprefix(CHANNEL_METRIC_PREFIX)
            channels.setdefault(row.subject, {})[figure] = present(row)
        elif row.metric in spend_metrics:
            if ctx.is_administrator:
                forecasts[row.metric] = present(row)
                kind = spend_metrics[row.metric]
                spend[kind] = await spend_projection(session, ctx.account.id, kind, row)
        else:
            forecasts[row.metric] = present(row)
            if row.metric == METRIC_CONVERSATIONS_DAILY:
                today = datetime.now(UTC).astimezone(ZoneInfo(row.timezone)).date()
                start = today - timedelta(days=ACTUAL_DAYS - 1)
                counts = await daily_counts(session, ctx.account.id, row.timezone, start, today)
                forecasts[row.metric]["actual"] = [
                    {"date": (start + timedelta(days=i)).isoformat(), "value": int(v)}
                    for i, v in enumerate(counts)
                ]
    return {"enabled": True, "forecasts": forecasts, "channels": channels, "spend": spend}


@router.get("/summary")
async def account_summary(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The last four weeks in a few facts (F18): any member, like Reportes.
    The next week's range only where forecasts are on."""
    from app.domains.forecasts.summary import summary

    return await summary(session, ctx.account)
