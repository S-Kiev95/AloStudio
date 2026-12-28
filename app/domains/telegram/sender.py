"""Telegram outbound — text and attachments via Bot API.

Ported from:
  reference/chatwoot/app/services/telegram/send_on_telegram_service.rb
  reference/chatwoot/app/models/channel/telegram.rb
    (send_message, message_request)

POSTs to ``https://api.telegram.org/bot<bot_token>/sendMessage``
with JSON body ``{chat_id, text}`` plus optional
``reply_to_message_id`` from
``content_attributes.in_reply_to_external_id``. The bot token
lives in the URL (no auth header — Telegram's REST convention).

5g.3 scope:
  * Plain text messages.
  * Attachments, one per send, uploaded by us: by link Telegram takes
    only some kinds of file.
  * ``reply_to_message_id`` for quoted-reply UX.
  * Stamps Telegram's returned ``message_id`` on
    ``messages.source_id`` so the inbound dedup works on edits.

Deferred:
  * Telegram Business mode (``business_connection_id`` body field) —
    Phase 9 follow-up.
  * Inline keyboards (``reply_markup``) — Phase 8 bot infra.
  * MarkdownV2 escaping — Chatwoot uses a TelegramRenderer that
    sanitises markdown; defer to a later sub-phase.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import release_connection
from app.domains.conversations.models import Attachment, Conversation, Message
from app.domains.conversations.service import update_message_status
from app.domains.email.attachments import FetchedFile, fetch_attachments
from app.domains.inboxes.models import TelegramChannel

log = logging.getLogger(__name__)

# The Bot API's own limits for an uploaded file.
_MAX_FILE_BYTES = 50 * 1024 * 1024
_MAX_PHOTO_BYTES = 10 * 1024 * 1024


def _api_url(channel: TelegramChannel, method: str = "sendMessage") -> str:
    return f"https://api.telegram.org/bot{channel.bot_token}/{method}"


def _file_method(file: FetchedFile) -> tuple[str, str]:
    """The Bot API method that shows ``file`` best, and its field. Telegram
    takes few formats in each; any other file goes as a document."""
    if (
        file.maintype == "image"
        and file.subtype in ("jpeg", "png", "webp")
        and len(file.content) <= _MAX_PHOTO_BYTES
    ):
        return "sendPhoto", "photo"
    if file.maintype == "video" and file.subtype == "mp4":
        return "sendVideo", "video"
    if file.maintype == "audio" and file.subtype == "ogg":
        return "sendVoice", "voice"
    if file.maintype == "audio" and file.subtype in ("mpeg", "mp4", "x-m4a"):
        return "sendAudio", "audio"
    return "sendDocument", "document"


def _reply_to_message_id(message: Message) -> int | None:
    """Mirror ``Channel::Telegram#reply_to_message_id``.

    Reads ``content_attributes.in_reply_to_external_id`` and coerces
    to int (Telegram's ``message_id`` is a Bot API integer).
    """
    ca = message.content_attributes or {}
    if not isinstance(ca, dict):
        return None
    raw = ca.get("in_reply_to_external_id")
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


async def _fail(session: AsyncSession, message: Message, reason: str) -> bool:
    await update_message_status(
        session, message=message, status="failed", external_error=reason
    )
    return False


def _error_text(resp: httpx.Response) -> str:
    """Telegram's own reason (``{"ok": false, "description": "…"}``)."""
    try:
        payload = resp.json()
    except ValueError:
        payload = None
    reason = payload.get("description") if isinstance(payload, dict) else None
    return f"Telegram: {reason or f'error {resp.status_code}'}"


async def send_text_telegram(
    session: AsyncSession,
    *,
    channel: TelegramChannel,
    message: Message,
    chat_id: int | str,
) -> bool:
    """POST a text message to Telegram's Bot API."""
    if not _can_send(channel, message, chat_id):
        return False
    body: dict[str, Any] = {
        "chat_id": chat_id,
        "text": message.content or "",
    }
    reply_to = _reply_to_message_id(message)
    if reply_to is not None:
        body["reply_to_message_id"] = reply_to
    return await _post_send(
        session, channel=channel, message=message, method="sendMessage", json=body
    )


async def send_attachment_telegram(
    session: AsyncSession,
    *,
    channel: TelegramChannel,
    message: Message,
    chat_id: int | str,
    attachment: Attachment,
) -> bool:
    """Upload one attachment to Telegram's Bot API."""
    if not _can_send(channel, message, chat_id):
        return False
    await release_connection(session)
    fetched = await fetch_attachments(
        [attachment], max_bytes=_MAX_FILE_BYTES, max_total=_MAX_FILE_BYTES
    )
    if not fetched:
        return await _fail(
            session, message, "No se pudo leer el archivo, o pesa más de 50 MB."
        )
    file = fetched[0]
    data = {"chat_id": str(chat_id)}
    reply_to = _reply_to_message_id(message)
    if reply_to is not None:
        data["reply_to_message_id"] = str(reply_to)
    method, field = _file_method(file)
    return await _post_send(
        session,
        channel=channel,
        message=message,
        method=method,
        data=data,
        files={field: (file.filename, file.content, f"{file.maintype}/{file.subtype}")},
        timeout=60.0,
    )


def _can_send(
    channel: TelegramChannel, message: Message, chat_id: int | str
) -> bool:
    if not channel.bot_token:
        log.warning(
            "telegram.send.skip reason=missing_bot_token channel_id=%s",
            channel.id,
        )
        return False
    if not chat_id:
        log.warning(
            "telegram.send.skip reason=missing_chat_id channel_id=%s message_id=%s",
            channel.id,
            message.id,
        )
        return False
    return True


async def _post_send(
    session: AsyncSession,
    *,
    channel: TelegramChannel,
    message: Message,
    method: str,
    timeout: float = 15.0,
    **request: Any,
) -> bool:
    """POST one send to the Bot API and stamp the returned message_id.

    Returns ``True`` on success, ``False`` on transport / 4xx / 5xx (logged
    but never raised); a failed send marks the message with the reason.
    """
    await release_connection(session)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(_api_url(channel, method), **request)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        log.warning(
            "telegram.send.transport_error channel_id=%s err=%s",
            channel.id,
            type(exc).__name__,
        )
        return await _fail(session, message, "No se pudo contactar a Telegram.")
    if resp.status_code >= 400:
        log.warning(
            "telegram.send.api_error channel_id=%s status=%s body=%s",
            channel.id,
            resp.status_code,
            resp.text[:500],
        )
        return await _fail(session, message, _error_text(resp))
    try:
        payload = resp.json()
    except ValueError:
        return False

    # Telegram success shape: ``{"ok": true, "result": {"message_id": N, ...}}``.
    if not isinstance(payload, dict) or not payload.get("ok"):
        log.warning(
            "telegram.send.bot_error channel_id=%s body=%s",
            channel.id,
            payload,
        )
        return await _fail(session, message, _error_text(resp))
    result = payload.get("result")
    mid = result.get("message_id") if isinstance(result, dict) else None
    if mid is not None:
        message.source_id = str(mid)
        session.add(message)
        await session.flush()
    log.info(
        "telegram.send.ok channel_id=%s message_id=%s tg_message_id=%s",
        channel.id,
        message.id,
        mid,
    )
    return True


def chat_id_for(conversation: Conversation) -> int | str | None:
    """Mirror ``Channel::Telegram#chat_id`` —
    ``conversation.additional_attributes['chat_id']``.

    Returns ``None`` when the conversation row predates the 5g.2
    ingest (no chat_id stamped); the caller short-circuits.
    """
    attrs = conversation.additional_attributes or {}
    if not isinstance(attrs, dict):
        return None
    chat_id = attrs.get("chat_id")
    if chat_id is None:
        return None
    return chat_id


__all__ = ["chat_id_for", "send_attachment_telegram", "send_text_telegram"]
