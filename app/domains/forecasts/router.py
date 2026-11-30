"""``GET /api/v1/accounts/{id}/forecasts`` — the account's predictions (F18).

Any member of the account: they are totals, like the reports. ``enabled``
is false when the server has no model installed or the plan doesn't
include forecasts; the panel then shows only the past.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.domains.billing.service import plan_allows_forecasts
from app.domains.forecasts.models import Forecast
from app.domains.forecasts.runner import forecasts_enabled
from app.domains.forecasts.service import present

router = APIRouter(prefix="/api/v1/accounts/{account_id}/forecasts", tags=["forecasts"])


@router.get("")
async def account_forecasts(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    if not forecasts_enabled() or not await plan_allows_forecasts(session, ctx.account.id):
        return {"enabled": False, "forecasts": {}}
    rows = (await session.exec(select(Forecast).where(Forecast.account_id == ctx.account.id))).all()
    return {"enabled": True, "forecasts": {row.metric: present(row) for row in rows}}
