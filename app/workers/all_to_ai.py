"""ARQ task that gives every open conversation of an account to its AI
(:mod:`app.domains.ai_agent.all_to_ai`): one call to Meta per conversation
takes minutes, longer than a request should."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

log = logging.getLogger(__name__)

JOB_TIMEOUT_SECONDS = 3600


async def enqueue_all_to_ai(*, account_id: int, user_id: int) -> None:
    """Queue the run. Runs inline with no worker, like ``enqueue_draw``."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning("all_to_ai.no_pool account=%s err=%s — running inline", account_id, exc)
        await all_to_ai_task({}, account_id, user_id)
        return
    try:
        await pool.enqueue_job("all_to_ai_task", account_id, user_id)
    finally:
        await pool.aclose()


async def all_to_ai_task(ctx: dict[str, Any], account_id: int, user_id: int) -> dict[str, Any]:
    from app.core.db import get_session_factory
    from app.domains.ai_agent.all_to_ai import run

    engine = ctx.get("engine") if isinstance(ctx, dict) else None
    factory = (
        async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )
        if engine is not None
        else get_session_factory()
    )
    async with factory() as session:
        return await run(session, account_id=account_id, user_id=user_id)


__all__ = ["JOB_TIMEOUT_SECONDS", "all_to_ai_task", "enqueue_all_to_ai"]
