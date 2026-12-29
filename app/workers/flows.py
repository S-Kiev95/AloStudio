"""ARQ tasks that run the flows (F25, :mod:`app.domains.flows.engine`).

A run is queued once the message that started it, or that answered it, is
saved. The ones whose wait is over, and the ones a stopped worker left half
way, are taken every minute.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.after_commit import AfterCommit

log = logging.getLogger(__name__)

# What a minute takes, and how many at the same time, each with its session.
PER_MINUTE = 200
AT_ONCE = 5


def enqueue_after_commit(session: AsyncSession, run_id: int) -> None:
    """Run it when this session's transaction commits."""
    _runs.add(session, run_id)


async def _enqueue_all(run_ids: list[int]) -> None:
    """Best effort: what isn't queued here goes out within the minute."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
        try:
            for run_id in dict.fromkeys(run_ids):
                await pool.enqueue_job("run_flow_task", run_id)
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        log.warning("flows.not_queued runs=%s err=%s", run_ids, exc)


_runs = AfterCommit("flows", _enqueue_all)


def _factory(ctx: dict[str, Any]) -> Any:
    from app.core.db import get_session_factory

    engine = ctx.get("engine")
    if engine is None:
        return get_session_factory()
    return async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )


async def run_flow_task(ctx: dict[str, Any], run_id: int) -> None:
    """One that breaks ends there: trying again could repeat a message."""
    from app.domains.flows import engine

    async with _factory(ctx)() as session:
        try:
            await engine.advance(session, run_id)
        except Exception:
            log.exception("flows.run_failed run=%s", run_id)
            await session.rollback()
            await engine.give_up(session, run_id)


async def run_due_flows_task(ctx: dict[str, Any]) -> int:
    from app.domains.flows import engine

    async with _factory(ctx)() as session:
        due = await engine.due(session, PER_MINUTE)
    free = asyncio.Semaphore(AT_ONCE)

    async def one(run_id: int) -> None:
        async with free:
            try:
                await run_flow_task(ctx, run_id)
            except Exception:  # The rest go on.
                log.exception("flows.run_lost run=%s", run_id)

    await asyncio.gather(*map(one, due))
    return len(due)


__all__ = ["enqueue_after_commit", "run_due_flows_task", "run_flow_task"]
