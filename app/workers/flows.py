"""ARQ tasks that run the flows (F25, :mod:`app.domains.flows.engine`).

A run is queued once the message that started it, or that answered it, is
saved. The ones whose wait is over are taken every minute.
"""

from __future__ import annotations

import asyncio
import logging
from functools import partial
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.after_commit import AfterCommit
from app.workers.due import enqueue, run_due, sessions

log = logging.getLogger(__name__)

_runs = AfterCommit("flows", partial(enqueue, "run_flow_task"))


def enqueue_after_commit(session: AsyncSession, run_id: int) -> None:
    """Run it when this session's transaction commits."""
    _runs.add(session, run_id)


async def run_flow_task(ctx: dict[str, Any], run_id: int) -> None:
    """One that breaks ends there: trying again could repeat a message."""
    from app.domains.flows import engine

    async with sessions(ctx)() as session:
        try:
            await engine.advance(session, run_id)
        except asyncio.CancelledError:
            # The worker is stopping (an update): the next one runs it again.
            await session.rollback()
            await engine.let_go(session, run_id)
            raise
        except Exception:
            log.exception("flows.run_failed run=%s", run_id)
            await session.rollback()
            await engine.give_up(session, run_id)


async def run_due_flows_task(ctx: dict[str, Any]) -> int:
    from app.domains.flows import engine

    return await run_due(ctx, engine.due, run_flow_task)


__all__ = ["enqueue_after_commit", "run_due_flows_task", "run_flow_task"]
