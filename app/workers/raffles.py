"""ARQ task that draws an Instagram raffle: reading every comment of a busy
post takes longer than a request should."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

log = logging.getLogger(__name__)

# Below DRAW_STALE_AFTER, so a draw is never started again while one runs.
JOB_TIMEOUT_SECONDS = 900


async def enqueue_draw(raffle_id: int, started_at: datetime) -> None:
    """Queue the draw. Runs inline with no worker, like ``enqueue_autoreply``."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning("raffles.no_pool raffle=%s err=%s — running inline", raffle_id, exc)
        await draw_raffle_task({}, raffle_id, started_at)
        return
    try:
        await pool.enqueue_job("draw_raffle_task", raffle_id, started_at)
    finally:
        await pool.aclose()


async def draw_raffle_task(
    ctx: dict[str, Any], raffle_id: int, started_at: datetime
) -> dict[str, Any]:
    from app.core.db import get_session_factory
    from app.domains.raffles.service import run_draw

    engine = ctx.get("engine") if isinstance(ctx, dict) else None
    factory = (
        async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )
        if engine is not None
        else get_session_factory()
    )
    async with factory() as session:
        return {"drawn": await run_draw(session, raffle_id, started_at)}


__all__ = ["JOB_TIMEOUT_SECONDS", "draw_raffle_task", "enqueue_draw"]
