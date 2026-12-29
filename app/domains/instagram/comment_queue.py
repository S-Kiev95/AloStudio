"""Automatic answers to comments, until Instagram takes them.

What a rule of the post or a flow (F25) answers is kept as a row
(:class:`InstagramCommentSend`), and a worker sends it. When it doesn't go
out:

  * a private message is tried again, less and less often, for the seven days
    Instagram gives. It takes one per comment, so none goes out twice;
  * a public reply, only if Instagram said it was too many at once. After a
    cut it may already be there, and everybody would see it twice.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.flows import comments as flows
from app.domains.flows import messages
from app.domains.inboxes.models import InstagramChannel
from app.domains.instagram.comments_client import create_reply
from app.domains.instagram.graph import RATE_LIMIT_CODES, graph_host
from app.domains.instagram.models import InstagramComment, InstagramCommentSend
from app.domains.instagram.post_autoreply_models import DELIVERY_DM, DELIVERY_PUBLIC
from app.domains.instagram.sender import PrivateReplyResult, send_private_reply_instagram

log = logging.getLogger(__name__)

# Private messages an account sends in an hour; Instagram takes 750. The rest
# wait for their turn.
PER_HOUR = 700
_HOUR = timedelta(hours=1)
# Until when an answer can go out, or makes sense.
_PRIVATE_FOR = timedelta(days=7)
_PUBLIC_FOR = timedelta(days=1)
_LONGEST_WAIT = 12 * 60  # Minutes between two tries.
# Meta's «invalid parameter»: that comment takes no private message, now or
# later (answered already, deleted, too old).
_NEVER = "100"


async def add(
    session: AsyncSession,
    comment: InstagramComment,
    *,
    delivery: str,
    text: str,
    step_id: int | None = None,
) -> None:
    """Queue an answer. ``step_id``: the flow's message it is; ``text`` is
    then what it says without buttons."""
    from app.workers.instagram_autoreply import enqueue_after_commit

    send = InstagramCommentSend(
        account_id=comment.account_id,
        channel_instagram_id=comment.channel_instagram_id,
        comment_id=comment.id,
        delivery=delivery,
        text=text,
        flow_step_id=step_id,
        next_attempt_at=datetime.now(UTC),
    )
    session.add(send)
    await session.flush()
    enqueue_after_commit(session, send.id)  # type: ignore[arg-type]


async def due(session: AsyncSession, limit: int) -> list[int]:
    rows = await session.exec(
        select(InstagramCommentSend.id)
        .where(col(InstagramCommentSend.next_attempt_at) <= datetime.now(UTC))
        .order_by(col(InstagramCommentSend.next_attempt_at))
        .limit(limit)
    )
    return [send_id for send_id in rows.all() if send_id is not None]


async def deliver(session: AsyncSession, send_id: int) -> None:
    """Try once. Nothing happens when it isn't its time, or another worker
    has it."""
    send = await _taken(session, send_id)
    if send is None:
        return
    comment = await session.get(InstagramComment, send.comment_id)
    channel = await session.get(InstagramChannel, send.channel_instagram_id)
    assert comment is not None and channel is not None  # Without them, no row.
    text, more = send.text, dict[str, Any]()
    if send.flow_step_id is not None:
        said = await flows.first_message(session, send.flow_step_id)
        if said is None:  # Its flow was stopped meanwhile.
            await _close(session, send, "stopped")
            return
        text, more = said
    host = await _host(session, channel)
    await session.commit()  # Nobody waits for Instagram with a connection.
    with graph_host(host):
        if send.delivery == DELIVERY_PUBLIC:
            reply = await create_reply(channel, ig_comment_id=comment.ig_comment_id, message=text)
            sent = PrivateReplyResult(
                reply.ok, error_code=reply.error_code, error=reply.error_message
            )
        else:
            sent, text, more = await _private(channel, comment, send, text, more)
    log.info(
        "instagram.autoreply.sent comment=%s delivery=%s ok=%s attempt=%s code=%s",
        send.comment_id,
        send.delivery,
        sent.ok,
        send.attempts,
        sent.error_code,
    )
    if not sent.ok:
        await _not_sent(session, send, comment, sent)
        return
    send.sent_at, send.next_attempt_at, send.error = datetime.now(UTC), None, None
    session.add(send)
    if send.flow_step_id is not None:
        # «Te escribimos por privado», now that it is true.
        under = await flows.public_reply(session, send.flow_step_id)
        if under is not None:
            await add(session, comment, delivery=DELIVERY_PUBLIC, text=under)
    await session.commit()
    if send.delivery == DELIVERY_DM:
        await _file(session, send, comment, channel, sent, text, more)


async def _taken(session: AsyncSession, send_id: int) -> InstagramCommentSend | None:
    """The row, for this worker alone, with one try more."""
    now = datetime.now(UTC)
    send = (
        await session.exec(
            select(InstagramCommentSend)
            .where(
                InstagramCommentSend.id == send_id,
                col(InstagramCommentSend.next_attempt_at) <= now,
            )
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    ).first()
    turn = None
    if send is not None:
        turn = await _turn(session, send, now)
        if turn is not None:
            send.next_attempt_at = turn
        else:
            send.attempts += 1
            # If this worker dies the private one is tried again.
            private = send.delivery == DELIVERY_DM
            send.next_attempt_at = now + _wait(send.attempts) if private else None
        session.add(send)
    await session.commit()
    return send if turn is None else None


async def _turn(
    session: AsyncSession, send: InstagramCommentSend, now: datetime
) -> datetime | None:
    """When the account can send another private message, if it isn't now."""
    if send.delivery != DELIVERY_DM:
        return None
    first = (
        await session.exec(
            select(InstagramCommentSend.sent_at)
            .where(
                InstagramCommentSend.channel_instagram_id == send.channel_instagram_id,
                InstagramCommentSend.delivery == DELIVERY_DM,
                col(InstagramCommentSend.sent_at) > now - _HOUR,
            )
            .order_by(col(InstagramCommentSend.sent_at).desc())
            .offset(PER_HOUR - 1)
            .limit(1)
        )
    ).first()
    return None if first is None else first + _HOUR


def _wait(attempts: int) -> timedelta:
    return timedelta(minutes=min(2**attempts, _LONGEST_WAIT))


async def _host(session: AsyncSession, channel: InstagramChannel) -> str:
    from app.domains.instagram.publishing_service import _graph_host_for_channel

    return await _graph_host_for_channel(session, channel)


async def _private(
    channel: InstagramChannel,
    comment: InstagramComment,
    send: InstagramCommentSend,
    text: str,
    more: dict[str, Any],
) -> tuple[PrivateReplyResult, str, dict[str, Any]]:
    """What happened, and what it said in the end."""
    message = messages.for_comment(text, more)
    sent = await send_private_reply_instagram(
        channel=channel, ig_comment_id=comment.ig_comment_id, text=text, message=message
    )
    later = RATE_LIMIT_CODES | {"transport_error"}
    if sent.ok or message == {"text": text} or sent.error_code in later:
        return sent, text, more
    # Meta's page on these only speaks of a text: the same, in words.
    sent = await send_private_reply_instagram(
        channel=channel, ig_comment_id=comment.ig_comment_id, text=send.text
    )
    return sent, send.text, {"flow": more["flow"]}


async def _not_sent(
    session: AsyncSession,
    send: InstagramCommentSend,
    comment: InstagramComment,
    sent: PrivateReplyResult,
) -> None:
    now = datetime.now(UTC)
    if send.delivery == DELIVERY_DM:
        worth = sent.error_code != _NEVER
        until = (comment.ig_created_at or comment.created_at) + _PRIVATE_FOR
    else:
        worth = sent.error_code in RATE_LIMIT_CODES
        until = send.created_at + _PUBLIC_FOR
    again = now + _wait(send.attempts)
    if not worth or again >= until:
        await _close(session, send, sent.error)
        return
    send.next_attempt_at, send.error = again, sent.error
    session.add(send)
    await session.commit()


async def _close(session: AsyncSession, send: InstagramCommentSend, error: str | None) -> None:
    """It won't go out."""
    send.next_attempt_at, send.error = None, error
    session.add(send)
    if send.flow_step_id is not None:
        await flows.gave_up(session, send.flow_step_id)
    await session.commit()


async def _file(
    session: AsyncSession,
    send: InstagramCommentSend,
    comment: InstagramComment,
    channel: InstagramChannel,
    sent: PrivateReplyResult,
    text: str,
    more: dict[str, Any],
) -> None:
    """Leave it in the inbox. A failure here never counts as one of the
    send: it is already delivered."""
    from app.domains.instagram.autoreply_service import record_private_reply

    if not sent.recipient_igsid:
        # Meta took it but named nobody: no contact to file it under.
        log.warning("instagram.autoreply.no_recipient_id comment=%s", comment.id)
        return
    try:
        message = await record_private_reply(
            session,
            comment=comment,
            channel=channel,
            text=text,
            recipient_igsid=sent.recipient_igsid,
            message_id=sent.message_id,
            more=more,
        )
        if message is not None and send.flow_step_id is not None:
            await flows.went_out(session, send.flow_step_id, message)
        await session.commit()
    except Exception:
        log.exception("instagram.autoreply.record_failed comment=%s", comment.id)
        await session.rollback()


__all__ = ["PER_HOUR", "add", "deliver", "due"]
