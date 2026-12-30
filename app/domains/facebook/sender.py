"""Facebook Messenger outbound — text and attachments via Graph API.

Ported from:
  reference/chatwoot/app/services/facebook/send_on_facebook_service.rb

Sends an outgoing :class:`Message` on a ``Channel::FacebookPage``
inbox by POSTing to ``graph.facebook.com/<vN>/me/messages`` with the
page access token as a query parameter (Meta's Messenger API uses
the query-param form rather than a Bearer header for this endpoint).

5d.4 scope:
  * Plain text messages.
  * Attachments, one per send: Meta downloads each from a signed link.
  * ``messaging_type: RESPONSE`` — a reply inside the 24-hour window.
    Chatwoot's ``ACCOUNT_UPDATE`` tag is retired: Meta refuses it with
    subcode 1893061. A refused send is marked failed, with Meta's reason.
  * Stamps Meta's returned ``message_id`` on ``messages.source_id``
    so 5d.3's delivery / read events can match against it.

Deferred to later phases:
  * ``input_select`` (quick_replies) — interactive UI.
  * ``HUMAN_AGENT`` tag, to reply past the 24-hour window. Needs Meta's
    Human Agent feature.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.db import release_connection
from app.domains.conversations.models import Attachment, Message
from app.domains.conversations.service import update_message_status
from app.domains.inboxes.models import FacebookPage
from app.domains.instagram.graph import meta_error_text

log = logging.getLogger(__name__)

# What the Send API knows; anything else goes as a plain file.
_SEND_TYPES = ("image", "audio", "video", "file")
# Meta answers after downloading the file: it allows itself 75 s for a video.
_ATTACHMENT_TIMEOUT = 80.0


def _api_url(channel: FacebookPage) -> str:
    """``https://graph.facebook.com/<vN>/me/messages?access_token=<page>``."""
    settings = get_settings()
    base = "https://graph.facebook.com"
    return (
        f"{base}/{settings.facebook_api_version}/me/messages"
        f"?access_token={channel.page_access_token}"
    )


async def send_text_message_facebook(
    session: AsyncSession,
    *,
    channel: FacebookPage,
    message: Message,
    to_psid: str,
) -> bool:
    """POST a text message to Meta's Messenger Graph endpoint."""
    return await _post_send(
        session,
        channel=channel,
        message=message,
        to_psid=to_psid,
        content={"text": message.content or ""},
    )


async def send_attachment_message_facebook(
    session: AsyncSession,
    *,
    channel: FacebookPage,
    message: Message,
    to_psid: str,
    attachment: Attachment,
) -> bool:
    """POST one attachment to Meta's Messenger Graph endpoint."""
    if attachment.id is None or not attachment.external_url:
        log.warning(
            "facebook.send.skip reason=attachment_without_blob channel_id=%s message_id=%s",
            channel.id,
            message.id,
        )
        return False

    # Imported lazily: the router imports models that import this module.
    from app.domains.conversations.attachments_router import (
        public_attachment_url,
    )

    kind = attachment.file_type_str
    return await _post_send(
        session,
        channel=channel,
        message=message,
        to_psid=to_psid,
        content={
            "attachment": {
                "type": kind if kind in _SEND_TYPES else "file",
                "payload": {"url": public_attachment_url(attachment.id)},
            }
        },
        timeout=_ATTACHMENT_TIMEOUT,
    )


async def _post_send(
    session: AsyncSession,
    *,
    channel: FacebookPage,
    message: Message,
    to_psid: str,
    content: dict[str, Any],
    timeout: float = 15.0,
) -> bool:
    """POST one send to Meta and stamp the returned mid.

    Returns ``True`` on success, ``False`` on transport / 4xx / 5xx
    (logged but never raised — same contract as the WhatsApp
    senders). On success ``message.source_id`` is stamped with the
    Meta message id.
    """
    if not channel.page_access_token:
        log.warning(
            "facebook.send.skip reason=missing_page_access_token channel_id=%s",
            channel.id,
        )
        return False
    if not to_psid:
        log.warning(
            "facebook.send.skip reason=missing_psid channel_id=%s message_id=%s",
            channel.id,
            message.id,
        )
        return False

    body: dict[str, Any] = {
        "recipient": {"id": to_psid},
        "message": content,
        "messaging_type": "RESPONSE",
    }
    url = _api_url(channel)
    await release_connection(session)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=body)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        log.warning(
            "facebook.send.transport_error channel_id=%s err=%s",
            channel.id,
            type(exc).__name__,
        )
        await update_message_status(
            session,
            message=message,
            status="failed",
            external_error="No se pudo contactar a Meta.",
        )
        return False
    if resp.status_code >= 400:
        log.warning(
            "facebook.send.api_error channel_id=%s status=%s body=%s",
            channel.id,
            resp.status_code,
            resp.text[:500],
        )
        await update_message_status(
            session,
            message=message,
            status="failed",
            external_error=meta_error_text(resp),
        )
        return False
    try:
        payload = resp.json()
    except ValueError:
        return False
    # Meta's success shape: {"recipient_id": "PSID", "message_id": "mid.x"}
    mid = payload.get("message_id") if isinstance(payload, dict) else None
    if mid:
        message.source_id = str(mid)
        session.add(message)
        await session.flush()
    log.info(
        "facebook.send.ok channel_id=%s message_id=%s mid=%s",
        channel.id,
        message.id,
        mid,
    )
    return True


__all__ = ["send_attachment_message_facebook", "send_text_message_facebook"]
