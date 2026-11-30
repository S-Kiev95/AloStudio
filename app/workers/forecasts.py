"""Nightly forecasts (F18): TimesFM predicts each account's conversations.

A no-op until ``FORECAST_PYTHON`` points at ``.venv-forecast``. The model
runs as a child process that exits when done (see
:mod:`app.domains.forecasts.runner`), so the worker doesn't keep its ~2 GB.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

# A model run per batch of series; generous, it is the middle of the night.
FORECASTS_JOB_TIMEOUT_SECONDS = 3600


def _session_factory(ctx: dict[str, Any]) -> Any:
    from app.core.db import get_session_factory

    engine = ctx.get("engine") if isinstance(ctx, dict) else None
    if engine is None:
        return get_session_factory()
    return async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )


async def compute_forecasts_task(ctx: dict[str, Any]) -> dict[str, Any]:
    from app.domains.forecasts.runner import forecasts_enabled

    if not forecasts_enabled():
        return {"skipped": "forecasts_off"}
    from app.domains.forecasts.service import compute_all

    async with _session_factory(ctx)() as session:
        return await compute_all(session)
