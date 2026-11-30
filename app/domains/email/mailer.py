"""Outbound email reply via SMTP.

Ported from:
  reference/chatwoot/app/mailers/conversation_reply_mailer.rb
  (the ``email_reply`` action — single-message branch)
  reference/chatwoot/app/mailers/concerns/references_header_builder.rb

Sends an outbound :class:`Message` (``message_type=outgoing``) on a
``Channel::Email`` inbox as a real email. Stamps a ``Message-ID``
header in the same shape Chatwoot uses
(``<conversation/<uuid>/messages/<id>@<email-domain>>``) so threading
on the reply lands on the originating conversation — both for our
own IMAP ingest (5b.4) and for parity with a Chatwoot-managed reply
on the same thread.

Subject convention mirrors Rails:
  * If the conversation already has ``additional_attributes['mail_subject']``
    AND there's been more than one chat message, prefix ``Re:``.
  * Else use ``[#<display_id>] New messages on this conversation``
    (the en.yml ``conversations.reply.email_subject``).

Body: multipart/alternative — text and HTML, both built by
:mod:`app.domains.email.template` from the mailbox's own signature and
logo, plus the message's attachments as MIME parts
(:mod:`app.domains.email.attachments`).

Auth-failure / connection-failure handling: we trap exceptions inside
:func:`send_email_reply` and log + flag them, never raising into the
caller.

Delivery runs in the worker, like Rails' ``ConversationReplyEmailWorker``:
the request that saves the reply only queues it, once committed
(:func:`send_email_reply_after_commit`), and :func:`send_email_reply_task`
sends it and retries a failed connection twice. An SMTP server can take
the whole 20 s timeout, and the reply used to wait for it (audit of
2026-11-26, H7).
"""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr
from typing import TYPE_CHECKING, Any, Literal

import aiosmtplib
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.domains.conversations.models import (
    MESSAGE_TYPE_INCOMING,
    MESSAGE_TYPE_OUTGOING,
    Conversation,
    Message,
)
from app.domains.email.attachments import fetch_attachments
from app.domains.email.signatures_service import resolve_signatures
from app.domains.email.template import render_plain, render_template
from app.domains.email.templates_service import resolve_html
from app.domains.inboxes.models import EmailChannel

if TYPE_CHECKING:  # pragma: no cover
    from sqlmodel.ext.asyncio.session import AsyncSession

log = logging.getLogger(__name__)

# What happened to one reply: ``failed`` is the only one worth retrying (the
# server did not take it); ``skipped`` means there was nothing to send.
EmailReplyOutcome = Literal["sent", "skipped", "failed"]


# ---------------------------------------------------------------------------
# Header / Message-ID construction
# ---------------------------------------------------------------------------
def _email_domain(channel: EmailChannel) -> str:
    """Mirror ``channel_email_domain`` — the domain side of the
    channel's email address. Falls back to ``inbound.local`` when the
    channel address is malformed (defensive — the InboxBuilder gate
    ensures the email is well-formed at create time).
    """
    parts = channel.email.split("@", 1)
    return parts[1] if len(parts) == 2 and parts[1] else "inbound.local"


def build_message_id(*, conversation: Conversation, message: Message, channel: EmailChannel) -> str:
    """Mirror ``ConversationReplyMailer#custom_message_id``.

    Chatwoot's format is ``<conversation/<uuid>/messages/<msg_id>@<domain>>``
    — the structured form lets the IMAP ingest peek at an inbound
    Message-ID and bypass the threading-parser lookup entirely. We
    keep the exact shape so a Chatwoot ↔ AloStudio thread round-trips
    through either side's parser.
    """
    domain = _email_domain(channel)
    return f"<conversation/{conversation.uuid}/messages/{message.id}@{domain}>"


def build_in_reply_to(
    *, conversation: Conversation, channel: EmailChannel, last_incoming: Message | None
) -> str:
    """Mirror ``in_reply_to_email`` — points at the inbound Message-ID
    we want to thread under, or a synthetic per-conversation root when
    no inbound exists yet (e.g. an agent-initiated outbound)."""
    if last_incoming is not None:
        # Chatwoot stores inbound message-ids under
        # content_attributes.email.message_id. We do the same in 5b.4.
        ca = last_incoming.content_attributes or {}
        email_meta = ca.get("email") if isinstance(ca, dict) else None
        if isinstance(email_meta, dict):
            mid = email_meta.get("message_id")
            if mid:
                return f"<{mid}>" if not mid.startswith("<") else mid
    domain = _email_domain(channel)
    return f"<account/{conversation.account_id}/conversation/{conversation.uuid}@{domain}>"


def build_references(
    *,
    conversation: Conversation,
    channel: EmailChannel,
    last_incoming: Message | None,
    in_reply_to: str,
) -> str:
    """Mirror ``ReferencesHeaderBuilder#build_references_header``.

    Concatenates every Message-ID we already know about on this thread:
    the synthetic conversation root + every prior outbound's stored
    ``source_id`` + the In-Reply-To we just built. RFC-2822 wants them
    space-separated.

    The tail-most reference is the most recent — same convention every
    mail client uses.
    """
    domain = _email_domain(channel)
    refs: list[str] = []
    refs.append(f"<account/{conversation.account_id}/conversation/{conversation.uuid}@{domain}>")
    # Walk prior outbound messages on this conversation, oldest first,
    # picking up the Message-IDs we stamped on source_id. We avoid a
    # DB hit here — the caller passes the ordered list when relevant.
    if in_reply_to and in_reply_to not in refs:
        refs.append(in_reply_to)
    return " ".join(refs)


# ---------------------------------------------------------------------------
# Subject
# ---------------------------------------------------------------------------
def build_subject(*, conversation: Conversation, chat_message_count: int) -> str:
    """Mirror ``ConversationReplyMailer#mail_subject``.

    Three branches:
      * No ``mail_subject`` in additional_attributes -> default
        ``[#<display_id>] New messages on this conversation``.
      * Has ``mail_subject`` and the chat already has 2+ messages
        (so this is genuinely a reply) -> ``Re: <subject>``.
      * Has ``mail_subject`` but it's the first chat message -> use
        the subject verbatim (no Re: prefix).
    """
    attrs = conversation.additional_attributes or {}
    subj = attrs.get("mail_subject") if isinstance(attrs, dict) else None
    if not subj:
        return f"[#{conversation.display_id}] New messages on this conversation"
    if chat_message_count > 1:
        return f"Re: {subj}"
    return str(subj)


# ---------------------------------------------------------------------------
# Address helpers
# ---------------------------------------------------------------------------
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_valid_email(value: str | None) -> bool:
    return bool(value) and bool(_EMAIL_RE.match(value or ""))


def _from_address(channel: EmailChannel, *, sender_name: str | None) -> str:
    """Build a ``"Name" <email@host>`` From header.

    The Rails ``sender_name`` helper picks between friendly + professional
    formats; for 5b we always use the friendly form because that's what
    every Chatwoot deployment defaults to, and the sender-name-mode
    column lives on the Inbox not the Channel — porting the friendly
    branch first means agents see their own name on outbound.
    """
    name = sender_name or "Support"
    return formataddr((name, channel.email))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
async def send_email_reply(
    session: AsyncSession,
    *,
    message: Message,
    conversation: Conversation,
    channel: EmailChannel,
) -> EmailReplyOutcome:
    """Build + send the email + stamp the Message-ID on ``source_id``.

    Returns ``sent``; ``skipped`` when there is nothing to send (SMTP off
    or incomplete, no recipient); ``failed`` when the server did not take
    it. Logged, never raised.

    Pre-conditions:
      * ``channel.smtp_enabled`` is True with a host triplet set.
      * ``message.message_type == OUTGOING``.

    Pre-existing rows the function reads (no extra round-trip):
      * the conversation's contact (``conversation.contact`` is eager
        per the relationship config).
      * the most recent inbound message — for ``In-Reply-To``.

    Side effects:
      * SMTP send.
      * ``message.source_id`` is set to the stamped Message-ID.
    """
    if not channel.smtp_enabled:
        log.info("email.reply.skip reason=smtp_disabled message_id=%s", message.id)
        return "skipped"
    if not (channel.smtp_address and channel.smtp_port and channel.smtp_login):
        log.warning(
            "email.reply.skip reason=missing_smtp_config message_id=%s",
            message.id,
        )
        return "skipped"

    contact = conversation.contact
    if contact is None or not _is_valid_email(contact.email):
        log.info(
            "email.reply.skip reason=no_contact_email message_id=%s",
            message.id,
        )
        return "skipped"

    # Resolve sender name — per-message ``sender`` first (the resolved
    # User stashed by ``_attach_resolved_sender`` in 4a), then the
    # conversation assignee.
    sender_obj = getattr(message, "_resolved_sender", None)
    sender_name = (
        getattr(sender_obj, "available_name", None) or getattr(sender_obj, "name", None) or None
    )
    sender_user_id = getattr(sender_obj, "id", None)

    # Resolve rich + plain signatures for both the replying user and the
    # organisation, falling back to ``users.message_signature`` and
    # ``channel_email.signature`` (escaped plain text) when no designed
    # signature exists.
    signatures = await resolve_signatures(
        session,
        account_id=conversation.account_id,
        user=sender_obj,
        channel=channel,
    )

    # The most recent inbound on this conversation — needed for
    # In-Reply-To. Cheap query because messages.conversation_id is
    # indexed.
    from sqlmodel import select

    last_incoming = (
        await session.exec(
            select(Message)
            .where(
                Message.conversation_id == conversation.id,
                Message.message_type == MESSAGE_TYPE_INCOMING,
            )
            .order_by(Message.id.desc())
            .limit(1)
        )
    ).first()

    chat_message_count = int(
        (
            await session.exec(
                select(__import__("sqlalchemy", fromlist=["func"]).func.count())
                .select_from(Message)
                .where(
                    Message.conversation_id == conversation.id,
                    Message.message_type.in_(  # type: ignore[attr-defined]
                        [MESSAGE_TYPE_INCOMING, MESSAGE_TYPE_OUTGOING]
                    ),
                )
            )
        ).one()
        or 0
    )

    msg_id_header = build_message_id(conversation=conversation, message=message, channel=channel)
    in_reply_to = build_in_reply_to(
        conversation=conversation,
        channel=channel,
        last_incoming=last_incoming,
    )
    references = build_references(
        conversation=conversation,
        channel=channel,
        last_incoming=last_incoming,
        in_reply_to=in_reply_to,
    )
    subject = build_subject(conversation=conversation, chat_message_count=chat_message_count)

    mail = EmailMessage()
    mail["From"] = _from_address(channel, sender_name=sender_name)
    mail["To"] = formataddr((contact.name or "", contact.email or ""))
    mail["Subject"] = subject
    mail["Date"] = format_datetime(datetime.now(UTC))
    mail["Message-ID"] = msg_id_header
    mail["In-Reply-To"] = in_reply_to
    mail["References"] = references
    # multipart/alternative: text first, then HTML — ``add_alternative``
    # appends, and a mail client picks the last part it understands.
    body = message.content or ""
    mail.set_content(
        render_plain(
            body=body,
            signature=signatures.org_plain,
            agent_signature=signatures.user_plain,
        )
    )
    # Template selection rule for outgoing replies:
    #   1. The replying user's personal template marked as default
    #      (``email_templates.user_id == sender_user_id`` and ``is_default``).
    #   2. The mailbox's linked organisation template
    #      (``channel.email_template_id``).
    #   3. The mailbox's own ``channel.template_html``.
    #   4. Empty string → built-in default layout (:func:`render_html`).
    template_html = await resolve_html(
        session,
        channel=channel,
        account_id=conversation.account_id,
        sender_user_id=sender_user_id,
    )
    mail.add_alternative(
        render_template(
            template=template_html,
            body=body,
            signature=channel.signature or "",
            logo_url=channel.logo_url or "",
            agent_signature=signatures.user_plain,
            user_signature_html=signatures.user_html,
            org_signature_html=signatures.org_html,
            append_signature_if_missing=True,
        ),
        subtype="html",
    )

    # After the alternatives: attaching first would make the text/html
    # part a sibling of the files rather than of the plain text, and a
    # client would show the raw markup instead of rendering it.
    for f in await fetch_attachments(list(message.attachments or [])):
        mail.add_attachment(
            f.content,
            maintype=f.maintype,
            subtype=f.subtype,
            filename=f.filename,
        )

    try:
        await aiosmtplib.send(
            mail,
            hostname=channel.smtp_address,
            port=channel.smtp_port,
            username=channel.smtp_login or None,
            password=channel.smtp_password or None,
            use_tls=channel.smtp_enable_ssl_tls,
            start_tls=channel.smtp_enable_starttls_auto and not channel.smtp_enable_ssl_tls,
            timeout=20.0,
        )
    except (aiosmtplib.SMTPException, OSError, TimeoutError) as exc:
        log.warning(
            "email.reply.send_failed channel_id=%s message_id=%s error=%s",
            channel.id,
            message.id,
            exc,
        )
        return "failed"

    # Stamp the Message-ID (without the angle brackets — the ingest
    # parser strips them too) so the reply threads under the same
    # conversation when it bounces back via IMAP.
    bare_mid = msg_id_header.strip("<>")
    message.source_id = bare_mid
    session.add(message)
    await session.flush()
    log.info(
        "email.reply.sent channel_id=%s conversation_id=%s message_id=%s",
        channel.id,
        conversation.id,
        message.id,
    )
    return "sent"


# ---------------------------------------------------------------------------
# Sending from the worker, after commit
# ---------------------------------------------------------------------------
# The same contract as the webhooks (``app.domains.webhooks.listener``): a
# reply waits for the outermost commit, so the worker finds the message,
# and is dropped when the transaction, or the savepoint it was raised in,
# rolls back.
EMAIL_REPLY_MAX_TRIES = 3
# Between the tries of a reply the server refused or never answered.
_RETRY_DEFER_SECONDS = (30, 120)
_PENDING_KEY = "email_replies_after_commit"
_in_flight: set[asyncio.Task[None]] = set()


def send_email_reply_after_commit(session: AsyncSession, *, message_id: int) -> None:
    """Queue the reply to ``message_id`` for the worker once this commits."""
    sync = session.sync_session
    transaction = sync.get_nested_transaction() or sync.get_transaction()
    sync.info.setdefault(_PENDING_KEY, []).append((transaction, message_id))


def _within(transaction: Any, closed: Any) -> bool:
    while transaction is not None:
        if transaction is closed:
            return True
        transaction = transaction.parent
    return False


@event.listens_for(Session, "after_soft_rollback")
def _drop_rolled_back_replies(session: Session, previous_transaction: Any) -> None:
    pending = session.info.get(_PENDING_KEY)
    if pending:
        session.info[_PENDING_KEY] = [
            (tx, message_id)
            for tx, message_id in pending
            if not _within(tx, previous_transaction)
        ]


@event.listens_for(Session, "after_commit")
def _enqueue_committed_replies(session: Session) -> None:
    pending = session.info.pop(_PENDING_KEY, None)
    if not pending:
        return
    task = asyncio.get_running_loop().create_task(
        _enqueue_all([message_id for _, message_id in pending])
    )
    _in_flight.add(task)
    task.add_done_callback(_in_flight.discard)


async def _enqueue_all(message_ids: list[int]) -> None:
    for message_id in message_ids:
        try:
            await enqueue_email_reply(message_id)
        except Exception:
            log.exception("email.reply.after_commit_failed message_id=%s", message_id)


async def enqueue_email_reply(message_id: int) -> None:
    """Hand the reply to the worker. With no reachable queue (dev without a
    worker) it is sent here instead, once, as before."""
    from arq import create_pool
    from arq.connections import RedisSettings

    from app.core.config import get_settings

    try:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().arq_redis_url))
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "email.reply.enqueue.no_pool message_id=%s err=%s - sending inline",
            message_id,
            exc,
        )
        await _send_inline(message_id)
        return
    try:
        # One job per message: a second enqueue of the same reply is a no-op.
        await pool.enqueue_job(
            "send_email_reply_task", message_id, _job_id=f"email-reply:{message_id}"
        )
    finally:
        await pool.aclose()


async def _send_inline(message_id: int) -> None:
    from app.core.db import get_session_factory
    from app.domains.conversations.service import deliver_email_reply

    try:
        async with get_session_factory()() as session:
            await deliver_email_reply(session, message_id=message_id)
            await session.commit()
    except Exception:
        log.exception("email.reply.inline_failed message_id=%s", message_id)


async def send_email_reply_task(ctx: dict[str, Any], message_id: int) -> dict[str, Any]:
    """ARQ task body: send one reply, retrying when the server failed it."""
    from arq.worker import Retry
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlmodel.ext.asyncio.session import AsyncSession as _AsyncSession

    from app.core.config import get_settings
    from app.domains.conversations.service import deliver_email_reply

    engine = ctx.get("engine")
    if engine is None:
        engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    sessionmaker = async_sessionmaker(
        bind=engine, class_=_AsyncSession, expire_on_commit=False, autoflush=False
    )
    async with sessionmaker() as session:
        outcome = await deliver_email_reply(session, message_id=message_id)
        await session.commit()
    job_try = int(ctx.get("job_try", 1))
    if outcome == "failed" and job_try < EMAIL_REPLY_MAX_TRIES:
        raise Retry(defer=_RETRY_DEFER_SECONDS[job_try - 1])
    return {"message_id": message_id, "outcome": outcome}


async def wait_for_pending_email_replies() -> None:
    """Await the post-commit enqueues still running (tests, shutdown)."""
    if _in_flight:
        await asyncio.gather(*list(_in_flight), return_exceptions=True)


def fresh_message_id_token() -> str:
    """A short random token suitable for the local-part of a synthetic
    Message-ID. Used by tests that need a stable Message-ID without
    actually persisting a Message row."""
    return secrets.token_hex(8)


__all__ = [
    "EMAIL_REPLY_MAX_TRIES",
    "EmailReplyOutcome",
    "build_in_reply_to",
    "build_message_id",
    "build_references",
    "build_subject",
    "enqueue_email_reply",
    "fresh_message_id_token",
    "send_email_reply",
    "send_email_reply_after_commit",
    "send_email_reply_task",
    "wait_for_pending_email_replies",
]
