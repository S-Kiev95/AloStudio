"""Work that waits in the database for a worker: the flows (F25) and the
answers to Instagram comments. It is queued once it is saved, and looked for
every minute too: what the queue lost, what was left for later, and what a
stopped worker left half way.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

log = logging.getLogger(__name__)

# What a minute takes, and how many at the same time, each with its session.
PER_MINUTE = 200
AT_ONCE = 5


async def enqueue(task: str, ids: list[int]) -> None:
    """Best effort: what isn't queued here goes out within the minute."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
        try:
            for item_id in dict.fromkeys(ids):
                await pool.enqueue_job(task, item_id)
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        log.warning("worker.not_queued task=%s ids=%s err=%s", task, ids, exc)


def sessions(ctx: dict[str, Any]) -> Any:
    from app.core.db import get_session_factory

    engine = ctx.get("engine")
    if engine is None:
        return get_session_factory()
    return async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )


async def run_due(
    ctx: dict[str, Any],
    due: Callable[[AsyncSession, int], Awaitable[list[int]]],
    run: Callable[[dict[str, Any], int], Awaitable[None]],
) -> int:
    """``run`` each one that ``due`` finds. One that breaks doesn't stop the
    rest."""
    async with sessions(ctx)() as session:
        ids = await due(session, PER_MINUTE)
    free = asyncio.Semaphore(AT_ONCE)

    async def one(item_id: int) -> None:
        async with free:
            try:
                await run(ctx, item_id)
            except Exception:
                log.exception("worker.due_failed task=%s id=%s", run.__name__, item_id)

    await asyncio.gather(*map(one, ids))
    return len(ids)


__all__ = ["enqueue", "run_due", "sessions"]
