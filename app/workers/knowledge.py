"""Reads the knowledge base's new documents into searchable pieces (F19).

Enqueued right after an upload (``process_knowledge_task`` with the
document) and run every two minutes for whatever is still pending — an
upload whose enqueue failed, or a download that will work next time.
One document at a time: text extraction is light, but a big spreadsheet
and its vectors take a while.

Images, scans, audio and video go to the media worker instead
(``process_knowledge_media_task`` in :mod:`app.workers.transcription`, on
its own queue, low priority): straight from the upload, or from here when
a PDF turns out to have scanned pages.

Once a day, ``forget_old_queries_task`` deletes the searches older than
twelve months (``QUERIES_KEPT``).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.knowledge.service import (
    TO_MEDIA,
    embed_missing,
    forget_old_queries,
    pending_ids,
    process_document,
)

log = logging.getLogger(__name__)

JOB_TIMEOUT_SECONDS = 900
PER_RUN = 5
# ``app.workers.transcription.QUEUE``: importing that module starts the
# media worker, so the name is repeated here (a test checks they match).
MEDIA_QUEUE = "arq:transcription"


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
            if done[str(one)] == TO_MEDIA:
                await enqueue_processing(one, media=True)
        if document_id is None:
            # Pieces read while the embedding service was down.
            try:
                embedded = await embed_missing(session)
            except Exception:
                await session.rollback()
                log.exception("knowledge.embed_missing_failed")
    return {"documents": done, "embedded": embedded}


async def forget_old_queries_task(ctx: dict[str, Any]) -> dict[str, int]:
    engine = ctx.get("engine") or create_async_engine(get_settings().database_url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with sessionmaker() as session:
        deleted = await forget_old_queries(session)
        await session.commit()
    if deleted:
        log.info("knowledge.queries_forgotten count=%s", deleted)
    return {"deleted": deleted}


async def enqueue_processing(document_id: int, *, media: bool = False) -> None:
    """Best effort: the cron picks it up anyway. ``media``: for the media
    worker (the document's ``reader``)."""
    from arq import create_pool
    from arq.connections import RedisSettings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning("knowledge.enqueue.no_pool document=%s err=%s", document_id, exc)
        return
    try:
        if media:
            await pool.enqueue_job(
                "process_knowledge_media_task",
                document_id,
                _job_id=f"knowledge-media:{document_id}",
                _queue_name=MEDIA_QUEUE,
            )
        else:
            await pool.enqueue_job(
                "process_knowledge_task", document_id, _job_id=f"knowledge:{document_id}"
            )
    finally:
        await pool.aclose()


__all__ = [
    "JOB_TIMEOUT_SECONDS",
    "MEDIA_QUEUE",
    "enqueue_processing",
    "forget_old_queries_task",
    "process_knowledge_task",
]
