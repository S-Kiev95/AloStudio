"""Messages scheduled in a conversation (F5): saved now, sent by the worker
at their time as the message of whoever last wrote them.

On WhatsApp, free text only goes out within 24 h of the contact's last
message, so it can only be scheduled until a few minutes before that window
closes (the worker runs once a minute). If it closed anyway by the time it
is due, the worker does not send it: it fails, the conversation says so and
its author gets a notification. A template goes out any time while the
number has it approved (otherwise it would go out as text).

The worker takes each one before sending it (``sending``, committed), like
the data exports: two runs never send the same one, and one that a stopped
run left half way fails instead of going out twice.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.i18n import DEFAULT_LOCALE, t
from app.domains.conversations.models import MESSAGE_STATUS_FAILED, Conversation
from app.domains.conversations.service import (
    MessageBuilderParams,
    create_message,
    whatsapp_window_closes_at,
)
from app.domains.inboxes.models import CHANNEL_TYPE_WHATSAPP, Inbox
from app.domains.scheduled_messages.models import (
    ERROR_SEND_FAILED,
    ERROR_WINDOW_CLOSED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    ScheduledMessage,
)

log = logging.getLogger(__name__)

# Shown above the composer: waiting, or failed and waiting for a decision.
OPEN = (STATUS_PENDING, STATUS_FAILED)
# Due ones sent per worker run; the rest go on the next minute.
BATCH = 100
# WhatsApp text is taken until this long before its window closes: the
# worker runs once a minute and sends one after the other.
SEND_MARGIN = timedelta(minutes=5)
# A run sends at most a batch, each in seconds.
JOB_TIMEOUT_SECONDS = 600
# «Sending» this long: the run that had it stopped.
STALE = timedelta(seconds=JOB_TIMEOUT_SECONDS + 300)


class ScheduleError(Exception):
    """It can't be scheduled like that; ``code`` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


async def _goes_as_whatsapp_text(
    session: AsyncSession, conversation: Conversation, template_params: dict[str, Any] | None
) -> bool:
    """Whether it goes out as WhatsApp free text, which needs the contact's
    24 h window: free text, or a template the number no longer has approved
    (the send falls back to its text, see ``_maybe_send_outbound_whatsapp``)."""
    from app.domains.inboxes.models import WhatsappChannel
    from app.domains.whatsapp.template_processor import process_template_params

    inbox = (
        await session.exec(
            select(Inbox.channel_type, Inbox.channel_id).where(Inbox.id == conversation.inbox_id)
        )
    ).first()
    if inbox is None or inbox[0] != CHANNEL_TYPE_WHATSAPP:
        return False
    if not template_params:
        return True
    channel = await session.get(WhatsappChannel, inbox[1])
    return (
        channel is None
        or process_template_params(template_params, channel.message_templates) is None
    )


async def _check(
    session: AsyncSession,
    conversation: Conversation,
    *,
    scheduled_at: datetime,
    template_params: dict[str, Any] | None,
) -> None:
    if scheduled_at <= _now():
        raise ScheduleError("in_past")
    if not await _goes_as_whatsapp_text(session, conversation, template_params):
        return
    closes_at = await whatsapp_window_closes_at(session, conversation)
    if closes_at is None or scheduled_at > closes_at - SEND_MARGIN:
        raise ScheduleError("window_closed")


async def list_open(session: AsyncSession, conversation: Conversation) -> list[ScheduledMessage]:
    """The ones not sent, by time (sent ones are in the conversation)."""
    rows = await session.exec(
        select(ScheduledMessage)
        .where(
            ScheduledMessage.conversation_id == conversation.id,
            col(ScheduledMessage.status).in_(OPEN),
        )
        .order_by(col(ScheduledMessage.scheduled_at))
    )
    return list(rows.all())


async def schedule(
    session: AsyncSession,
    conversation: Conversation,
    *,
    user_id: int | None,
    content: str,
    scheduled_at: datetime,
    template_params: dict[str, Any] | None = None,
    ai_reply_id: int | None = None,
) -> ScheduledMessage:
    """``ai_reply_id``: the AI suggestion the text came from, settled now.
    Raises :class:`ScheduleError`."""
    from app.domains.ai_agent.service import settle_scheduled_suggestion

    assert conversation.id is not None
    scheduled_at = _aware(scheduled_at)
    await _check(session, conversation, scheduled_at=scheduled_at, template_params=template_params)
    row = ScheduledMessage(
        account_id=conversation.account_id,
        conversation_id=conversation.id,
        user_id=user_id,
        content=content,
        template_params=template_params or None,
        scheduled_at=scheduled_at,
    )
    session.add(row)
    if ai_reply_id is not None:
        await settle_scheduled_suggestion(session, conversation.id, ai_reply_id, content)
    await session.flush()
    return row


async def _open_one(
    session: AsyncSession, conversation: Conversation, scheduled_id: int
) -> ScheduledMessage | None:
    # Locked: a run that wants to take it meanwhile waits for this change
    # and then finds it moved or gone; one already taken isn't open.
    return (
        await session.exec(
            select(ScheduledMessage)
            .where(
                ScheduledMessage.id == scheduled_id,
                ScheduledMessage.conversation_id == conversation.id,
                col(ScheduledMessage.status).in_(OPEN),
            )
            .with_for_update()
        )
    ).first()


async def reschedule(
    session: AsyncSession,
    conversation: Conversation,
    scheduled_id: int,
    *,
    user_id: int | None,
    content: str | None = None,
    scheduled_at: datetime | None = None,
) -> ScheduledMessage | None:
    """New text or time for one not sent yet; a failed one waits again.
    Whoever changes it sends it (``user_id``). A template keeps its text.
    ``None`` if there is none. Raises :class:`ScheduleError`."""
    row = await _open_one(session, conversation, scheduled_id)
    if row is None:
        return None
    if content is not None and row.template_params is None:
        row.content = content
    if scheduled_at is not None:
        row.scheduled_at = _aware(scheduled_at)
    await _check(
        session, conversation, scheduled_at=row.scheduled_at, template_params=row.template_params
    )
    row.user_id = user_id
    row.status = STATUS_PENDING
    row.error = None
    session.add(row)
    await session.flush()
    return row


async def cancel(session: AsyncSession, conversation: Conversation, scheduled_id: int) -> bool:
    row = await _open_one(session, conversation, scheduled_id)
    if row is None:
        return False
    await session.delete(row)
    await session.flush()
    return True


async def due_ids(session: AsyncSession, *, now: datetime | None = None) -> list[int]:
    rows = await session.exec(
        select(ScheduledMessage.id)
        .where(
            ScheduledMessage.status == STATUS_PENDING,
            col(ScheduledMessage.scheduled_at) <= (now or _now()),
        )
        .order_by(col(ScheduledMessage.scheduled_at))
        .limit(BATCH)
    )
    return [scheduled_id for scheduled_id in rows.all() if scheduled_id is not None]


async def _move(
    session: AsyncSession, scheduled_id: int, *where: Any, **values: Any
) -> ScheduledMessage | None:
    """Moves one to ``values`` in one statement if it still matches
    ``where`` (another run, or someone changing it, can be at it too), and
    commits. The row, when it moved."""
    moved = await session.exec(
        update(ScheduledMessage)
        .where(col(ScheduledMessage.id) == scheduled_id, *where)
        .values(**values)
    )
    await session.commit()
    if moved.rowcount == 0:
        return None
    return await session.get(ScheduledMessage, scheduled_id, populate_existing=True)


async def send(session: AsyncSession, scheduled_id: int) -> tuple[str | None, int | None]:
    """Sends one that is due, taken first; if this run stops while sending
    it, :func:`fail_stale` fails it later. Returns its new status (``None``
    when it is no longer due: cancelled, moved or taken by another run) and,
    when it failed, the notification its author got, for the caller to
    enqueue its mail and push."""
    now = _now()
    row = await _move(
        session,
        scheduled_id,
        col(ScheduledMessage.status) == STATUS_PENDING,
        col(ScheduledMessage.scheduled_at) <= now,
        status=STATUS_SENDING,
        updated_at=now,
    )
    if row is None:
        return None, None
    conversation = await session.get(Conversation, row.conversation_id)
    if conversation is None:
        return None, None
    try:
        if await _goes_as_whatsapp_text(session, conversation, row.template_params):
            closes_at = await whatsapp_window_closes_at(session, conversation)
            if closes_at is None or _now() >= closes_at:
                return await _fail(session, row, conversation, ERROR_WINDOW_CLOSED)
        message = await create_message(
            session,
            conversation=conversation,
            params=MessageBuilderParams(
                content=row.content,
                message_type="outgoing",
                template_params=row.template_params,
                content_attributes={"scheduled_message_id": row.id},
            ),
            user_id=row.user_id,
        )
        row.message_id = message.id
        if message.status == MESSAGE_STATUS_FAILED:
            # The channel refused it (Messenger and Instagram have their own
            # 24 h window): the conversation shows it failed and why.
            return await _fail(session, row, conversation, ERROR_SEND_FAILED)
        row.status = STATUS_SENT
        session.add(row)
        await session.commit()
        log.info("scheduled_messages.sent id=%s message_id=%s", scheduled_id, message.id)
        return STATUS_SENT, None
    except Exception:
        log.exception("scheduled_messages.send_failed id=%s", scheduled_id)
        await session.rollback()
    # A failed write leaves the transaction unusable; the rows come back.
    await session.refresh(row)
    conversation = await session.get(Conversation, row.conversation_id)
    if conversation is None:
        return None, None
    return await _fail(session, row, conversation, ERROR_SEND_FAILED)


async def stale_ids(session: AsyncSession, *, now: datetime | None = None) -> list[int]:
    """The ones a stopped run left «sending»."""
    rows = await session.exec(
        select(ScheduledMessage.id).where(
            ScheduledMessage.status == STATUS_SENDING,
            col(ScheduledMessage.updated_at) < (now or _now()) - STALE,
        )
    )
    return [scheduled_id for scheduled_id in rows.all() if scheduled_id is not None]


async def fail_stale(
    session: AsyncSession, scheduled_id: int, *, now: datetime | None = None
) -> tuple[str | None, int | None]:
    """One a stopped run left «sending» fails (it may or may not have gone
    out) like :func:`send` fails one, in one commit: if this stops too, the
    next run tries again. Locked, so two runs never fail it twice. Returns
    like :func:`send` (``None`` when it is no longer stale)."""
    row = (
        await session.exec(
            select(ScheduledMessage)
            .where(
                ScheduledMessage.id == scheduled_id,
                ScheduledMessage.status == STATUS_SENDING,
                col(ScheduledMessage.updated_at) < (now or _now()) - STALE,
            )
            .with_for_update()
        )
    ).first()
    if row is None:
        return None, None
    conversation = await session.get(Conversation, row.conversation_id)
    if conversation is None:
        return None, None
    log.warning("scheduled_messages.stale id=%s", scheduled_id)
    return await _fail(session, row, conversation, ERROR_SEND_FAILED)


async def _fail(
    session: AsyncSession, row: ScheduledMessage, conversation: Conversation, error: str
) -> tuple[str, int | None]:
    """Marks it failed, says so in the conversation and tells its author."""
    from app.domains.conversations.activities import create_activity_message
    from app.domains.notifications.models import NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED
    from app.domains.notifications.service import create_notification

    assert conversation.id is not None
    row.status = STATUS_FAILED
    row.error = error
    session.add(row)
    await create_activity_message(
        session,
        conversation=conversation,
        content=t(DEFAULT_LOCALE, f"scheduled_messages.activity.{error}"),
    )
    notification_id = None
    if row.user_id is not None:
        notification = await create_notification(
            session,
            account_id=row.account_id,
            user_id=row.user_id,
            notification_type=NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED,
            primary_actor_type="Conversation",
            primary_actor_id=conversation.id,
            meta={"reason": error},
        )
        notification_id = notification.id
    await session.commit()
    log.info("scheduled_messages.failed id=%s reason=%s", row.id, error)
    return STATUS_FAILED, notification_id


__all__ = [
    "BATCH",
    "JOB_TIMEOUT_SECONDS",
    "OPEN",
    "SEND_MARGIN",
    "STALE",
    "ScheduleError",
    "cancel",
    "due_ids",
    "fail_stale",
    "list_open",
    "reschedule",
    "schedule",
    "send",
    "stale_ids",
]
