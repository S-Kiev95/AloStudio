"""``GET /api/v1/accounts/{id}/forecasts`` — the account's predictions (F18).

Any member of the account: they are totals, like the reports. ``enabled``
is false when the server has no model installed or the plan doesn't
include forecasts; the panel then shows only the past.

``forecasts`` are the account's own (its conversations), by metric;
``channels`` each social network channel's, by channel id and figure
(``reach``, ``views``, ``accounts_engaged``, ``follows``); ``spend``, for
administrators only (like the Costs page), where the month's WhatsApp and
AI spend is heading against its cap.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.domains.billing.service import plan_allows_forecasts
from app.domains.forecasts.models import CHANNEL_METRIC_PREFIX, Forecast, spend_metric
from app.domains.forecasts.runner import forecasts_enabled
from app.domains.forecasts.service import SPEND_KINDS, present, spend_projection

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
