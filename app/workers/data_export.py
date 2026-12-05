"""Writes the data exports administrators ask for (F19, multitenant paso 5).

Enqueued right after the request (``export_account_task`` with the
export), and every ten minutes without one: an export whose enqueue
failed, one a stopped worker left half way (it fails, to be asked again),
and the ZIPs whose seven days went by (deleted from the store). One export
per run: it reads the whole account.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.data_export import service as svc

log = logging.getLogger(__name__)

JOB_TIMEOUT_SECONDS = svc.JOB_TIMEOUT_SECONDS


async def export_account_task(ctx: dict[str, Any], export_id: int | None = None) -> dict[str, Any]:
    from app.domains.notifications.mailer import enqueue_notification_email
    from app.domains.notifications.push import enqueue_notification_push

    engine = ctx.get("engine") or create_async_engine(get_settings().database_url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    done: dict[str, str] = {}
    async with sessionmaker() as session:
        stale = await svc.fail_stale(session)
        gone = await svc.expire(session)
        await session.commit()
        await svc.delete_stored(list(gone))
        ids = [export_id] if export_id is not None else await svc.pending_ids(session)
        for one in ids:
            status, notification_id = await svc.process(session, one)
            done[str(one)] = status
            if notification_id is not None:
                await enqueue_notification_email(notification_id)
                await enqueue_notification_push(notification_id)
    return {"exports": done, "stale": stale, "expired": len(gone)}


async def enqueue_export(export_id: int) -> None:
    """Best effort: the cron picks it up anyway."""
    from arq import create_pool
    from arq.connections import RedisSettings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning("data_export.enqueue.no_pool export=%s err=%s", export_id, exc)
        return
    try:
        await pool.enqueue_job("export_account_task", export_id, _job_id=f"data-export:{export_id}")
    finally:
        await pool.aclose()


__all__ = ["JOB_TIMEOUT_SECONDS", "enqueue_export", "export_account_task"]
