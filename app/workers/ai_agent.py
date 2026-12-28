"""ARQ task where AloStudio's AI answers a customer (PLAN.agente-ia.md, 2b).

Queued by :mod:`app.domains.ai_agent.service` for each customer message once
the transaction that saved it commits (dropped if it rolls back), and run a few
seconds later so a burst of messages ends up with one answer: each run gives
up unless its message is still the last one. The model call takes seconds,
so it never runs inside the webhook.

A run that can't happen (no queue) or crashes hands a conversation the live
AI held to the team, so no customer is left waiting on it.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.after_commit import AfterCommit

log = logging.getLogger(__name__)

# The customer often sends a thought in two or three messages.
_REPLY_DELAY = timedelta(seconds=4)


def enqueue_after_commit(session: AsyncSession, *, conversation_id: int, message_id: int) -> None:
    """Queue the run when this session's transaction commits."""
    _runs.add(session, (conversation_id, message_id))


async def _enqueue_all(runs: list[tuple[int, int]]) -> None:
    for conversation_id, message_id in dict.fromkeys(runs):
        if not await enqueue_ai_reply(conversation_id=conversation_id, message_id=message_id):
            await _rescue(None, conversation_id)


_runs = AfterCommit("ai_replies", _enqueue_all)


async def enqueue_ai_reply(*, conversation_id: int, message_id: int) -> bool:
    """Queue the run; False when there is no queue."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "ai_agent.no_pool conversation=%s message=%s err=%s",
            conversation_id,
            message_id,
            exc,
        )
        return False
    try:
        await pool.enqueue_job(
            "ai_reply_task",
            conversation_id,
            message_id,
            _job_id=f"ai_reply:{conversation_id}:{message_id}",
            _defer_by=_REPLY_DELAY,
        )
    finally:
        await pool.aclose()
    return True


def _factory(ctx: dict[str, Any] | None) -> Any:
    from app.core.db import get_session_factory

    engine = ctx.get("engine") if isinstance(ctx, dict) else None
    if engine is None:
        return get_session_factory()
    return async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


async def _rescue(ctx: dict[str, Any] | None, conversation_id: int) -> None:
    """Hand the conversation to the team if the live AI still holds it."""
    from app.domains.ai_agent.service import rescue

    try:
        async with _factory(ctx)() as session:
            await rescue(session, conversation_id)
            await session.commit()
    except Exception:
        log.exception("ai_agent.rescue_failed conversation=%s", conversation_id)


async def ai_reply_task(ctx: dict[str, Any], conversation_id: int, message_id: int) -> dict[str, Any]:
    """Run :func:`app.domains.ai_agent.service.answer` in its own session."""
    from app.domains.ai_agent.service import answer

    async with _factory(ctx)() as session:
        try:
            reply = await answer(session, conversation_id=conversation_id, message_id=message_id)
            await session.commit()
        except Exception:
            await session.rollback()
            log.exception("ai_agent.reply_failed conversation=%s", conversation_id)
            await _rescue(ctx, conversation_id)
            return {"conversation_id": conversation_id, "outcome": "error"}
    outcome = reply.status if reply is not None else "skipped"
    log.info("ai_agent.reply conversation=%s outcome=%s", conversation_id, outcome)
    return {"conversation_id": conversation_id, "outcome": outcome}


__all__ = ["ai_reply_task", "enqueue_after_commit", "enqueue_ai_reply"]
