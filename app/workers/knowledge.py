"""Reads the knowledge base's new documents into searchable pieces (F19).

Enqueued right after an upload (``process_knowledge_task`` with the
document) and run every two minutes for whatever is still pending — an
upload whose enqueue failed, or a download that will work next time.
One document at a time: text extraction is light, but a big spreadsheet
and its vectors take a while. Scans and audio (OCR, faster-whisper) come
in paso 4, in a worker of their own.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.knowledge.service import embed_missing, pending_ids, process_document

log = logging.getLogger(__name__)

JOB_TIMEOUT_SECONDS = 900
PER_RUN = 5


async def process_knowledge_task(ctx: dict[str, Any], document_id: int | None = None) -> dict[str, Any]:
    engine = ctx.get("engine") or create_async_engine(get_settings().database_url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    done: dict[str, str] = {}
    embedded = 0
    async with sessionmaker() as session:
        ids = [document_id] if document_id is not None else await pending_ids(session, limit=PER_RUN)
        for one in ids:
            try:
                done[str(one)] = await process_document(session, one)
            except Exception:
                await session.rollback()
                log.exception("knowledge.process_failed document=%s", one)
                done[str(one)] = "error"
        if document_id is None:
            # Pieces read while the embedding service was down.
            try:
                embedded = await embed_missing(session)
            except Exception:
                await session.rollback()
                log.exception("knowledge.embed_missing_failed")
    return {"documents": done, "embedded": embedded}


async def enqueue_processing(document_id: int) -> None:
    """Best effort: the cron picks it up anyway."""
    from arq import create_pool
    from arq.connections import RedisSettings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning("knowledge.enqueue.no_pool document=%s err=%s", document_id, exc)
        return
    try:
        await pool.enqueue_job(
            "process_knowledge_task", document_id, _job_id=f"knowledge:{document_id}"
        )
    finally:
        await pool.aclose()


__all__ = ["JOB_TIMEOUT_SECONDS", "enqueue_processing", "process_knowledge_task"]
