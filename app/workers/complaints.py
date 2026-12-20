"""ARQ task that writes a complaint's assessment (``complaints.assessment``)
right after the AI registers it, so the reviewer reads it in seconds; the
5-minute tick takes whatever this left pending."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

log = logging.getLogger(__name__)

TASK_NAME = "assess_complaint_task"
JOB_TIMEOUT_SECONDS = 120


async def enqueue_assessment(complaint_id: int) -> None:
    """Best effort: with no worker the tick writes it."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
        try:
            await pool.enqueue_job(TASK_NAME, complaint_id)
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        log.info("complaints.enqueue_failed complaint=%s err=%s", complaint_id, exc)


async def assess_complaint_task(ctx: dict[str, Any], complaint_id: int) -> dict[str, Any]:
    from app.core.db import get_session_factory
    from app.domains.complaints.assessment import assess
    from app.domains.complaints.models import ASSESSMENT_PENDING, Complaint

    engine = ctx.get("engine") if isinstance(ctx, dict) else None
    factory = (
        async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )
        if engine is not None
        else get_session_factory()
    )
    async with factory() as session:
        complaint = await session.get(Complaint, complaint_id)
        if complaint is None or complaint.assessment_status != ASSESSMENT_PENDING:
            return {"assessed": False}
        done = await assess(session, complaint)
        await session.commit()
    return {"assessed": done}


__all__ = ["JOB_TIMEOUT_SECONDS", "TASK_NAME", "assess_complaint_task", "enqueue_assessment"]
