"""Sends the messages the team scheduled in its conversations (F5), every
minute, each as the message of whoever last wrote it.

Each one gets its own session: one that fails, or a conversation another
process changed meanwhile, never touches the rest. Each is taken before it
is sent, so overlapping runs never send one twice; the ones a stopped run
left half way fail first. A WhatsApp text whose 24 h window closed does not
go out; its author gets a notification at once, by mail and push too if
they chose so.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.scheduled_messages import service as svc
from app.domains.scheduled_messages.models import STATUS_FAILED, STATUS_SENT

log = logging.getLogger(__name__)

JOB_TIMEOUT_SECONDS = svc.JOB_TIMEOUT_SECONDS


async def _announce(notification_id: int | None) -> None:
    """The failure's mail and push, right away: a run cut short by its
    timeout doesn't lose the ones already failed."""
    from app.domains.notifications.mailer import enqueue_notification_email
    from app.domains.notifications.push import enqueue_notification_push

    if notification_id is None:
        return
    await enqueue_notification_email(notification_id)
    await enqueue_notification_push(notification_id)


async def send_scheduled_messages_task(ctx: dict[str, Any]) -> dict[str, Any]:
    engine = ctx.get("engine") or create_async_engine(
        get_settings().database_url, pool_pre_ping=True
    )
    sessionmaker = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    counts = {STATUS_SENT: 0, STATUS_FAILED: 0}
    async with sessionmaker() as session:
        stale = await svc.stale_ids(session)
    for scheduled_id in stale:
        try:
            async with sessionmaker() as session:
                status, notification_id = await svc.fail_stale(session, scheduled_id)
        except Exception:
            # Still «sending»: the next run tries again.
            log.exception("scheduled_messages.worker.stale_error id=%s", scheduled_id)
            continue
        if status in counts:
            counts[status] += 1
        await _announce(notification_id)
    async with sessionmaker() as session:
        due = await svc.due_ids(session)
    for scheduled_id in due:
        try:
            async with sessionmaker() as session:
                status, notification_id = await svc.send(session, scheduled_id)
        except Exception:
            # Still pending if it wasn't taken; if it was, a later run
            # fails it (``fail_stale``).
            log.exception("scheduled_messages.worker.error id=%s", scheduled_id)
            continue
        if status in counts:
            counts[status] += 1
        await _announce(notification_id)
    return {"sent": counts[STATUS_SENT], "failed": counts[STATUS_FAILED]}


__all__ = ["JOB_TIMEOUT_SECONDS", "send_scheduled_messages_task"]
