"""Instagram DM outbound — text + attachments via Graph API.

Ported from:
  reference/chatwoot/app/services/instagram/base_send_service.rb
  reference/chatwoot/app/services/instagram/messenger/send_on_instagram_service.rb

Sends an outgoing :class:`Message` on a ``Channel::Instagram`` inbox by
POSTing to ``<graph host>/<vN>/me/messages`` with the channel's
``access_token`` as a query parameter. The host is per-channel — see
:mod:`app.domains.instagram.graph`.

Attachments mirror ``BaseSendService#send_attachments``: Meta takes **one
attachment per message**, so each becomes its own send, and it downloads
``payload.url`` from its own side — which is why we hand it a signed public
link (:func:`~app.domains.conversations.attachments_router.public_attachment_url`)
rather than the internal object-store URL.

A person's reply sent more than 24 h after the contact's last message
(and within 7 days) goes with the ``HUMAN_AGENT`` tag (F21, step 9):
Meta's only way past the 24-hour window on Instagram. It needs the
"Human Agent" permission on the Meta app; without it Meta refuses the send
and the message shows why. Never for the AI or automations.

Deferred:
  * ``appsecret_proof`` HMAC signing — production hardening (Phase 9).
  * The legacy IG-via-FB-page send path
    (``Channel::FacebookPage.instagram_id``) — sub-phase 5e.6.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import release_connection
from app.domains.conversations.models import (
    MESSAGE_TYPE_INCOMING,
    SENDER_TYPE_USER,
    Attachment,
    Message,
)
from app.domains.conversations.service import update_message_status
from app.domains.inboxes.models import InstagramChannel
from app.domains.instagram import buttons, cards, quick_replies
from app.domains.instagram.comments_client import _extract_error
from app.domains.instagram.graph import graph_base, meta_error_text

log = logging.getLogger(__name__)

# Rails' ``attachment_type``: Meta's Send API only accepts these four, so an
# ig_post / share / story_mention we forward degrades to ``file``.
_IG_SEND_TYPES = frozenset({"image", "audio", "video", "file"})


def _api_url(channel: InstagramChannel) -> str:
    """``<graph base>/me/messages?access_token=<channel>``.

    Reads the host from :func:`graph_base`, which is what the callers
    already set per channel — Facebook Login publishes through
    ``graph.facebook.com`` and Instagram Login through
    ``graph.instagram.com``. Hardcoding the Facebook host meant an
    Instagram-Login channel sent every DM to the wrong one; nothing else
    in the module noticed, because the only channel in use is a
    Facebook-Login one.

    It also pins the version once. This used to read
    ``facebook_api_version`` (v17) while comments and publishing went
    through ``meta_graph_api_version`` (v23) — two versions of the same
    API in one integration, and the older one long past its support window.
    """
    return f"{graph_base()}/me/messages?access_token={channel.access_token}"


async def _channel_api_url(session: AsyncSession, channel: InstagramChannel) -> str:
    """:func:`_api_url` on the channel's own host: an Instagram-Login
    channel sends through ``graph.instagram.com``. Nothing set it on the
    send path, so those channels sent to the Facebook host and failed."""
    from app.domains.instagram.graph import graph_host
    from app.domains.instagram.publishing_service import _graph_host_for_channel

    with graph_host(await _graph_host_for_channel(session, channel)):
        return _api_url(channel)


def _send_attachment_type(file_type: str) -> str:
    """Rails' ``attachment_type`` — anything Meta doesn't know is a file."""
    return file_type if file_type in _IG_SEND_TYPES else "file"


STANDARD_WINDOW = timedelta(hours=24)
HUMAN_AGENT_WINDOW = timedelta(days=7)


async def human_agent_tag(session: AsyncSession, message: Message) -> dict[str, Any]:
    """``{"messaging_type": "MESSAGE_TAG", "tag": "HUMAN_AGENT"}`` for a
    person's reply between 24 h and 7 days after the contact last wrote;
    ``{}`` otherwise (inside 24 h no tag is needed, past 7 days none helps)."""
    if message.sender_type != SENDER_TYPE_USER or message.conversation_id is None:
        return {}
    last = (
        await session.exec(
            select(func.max(Message.created_at)).where(
                Message.conversation_id == message.conversation_id,
                Message.message_type == MESSAGE_TYPE_INCOMING,
            )
        )
    ).one()
    if last is None:
        return {}
    if last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    age = datetime.now(UTC) - last
    if STANDARD_WINDOW < age <= HUMAN_AGENT_WINDOW:
        return {"messaging_type": "MESSAGE_TAG", "tag": "HUMAN_AGENT"}
    return {}


async def _post_send(
    session: AsyncSession,
    *,
    channel: InstagramChannel,
    message: Message,
    body: dict[str, Any],
) -> bool:
    """POST one send to Meta and stamp the returned mid.

    Returns ``True`` on success, ``False`` on transport / 4xx / 5xx (logged
    but never raised — same contract as the FB + WhatsApp senders). Rails'
    ``process_response`` stamps ``source_id`` on every successful send, so a
    message with attachments ends up carrying the last mid.
    """
    url = await _channel_api_url(session, channel)
    body = {**body, **await human_agent_tag(session, message)}
    await release_connection(session)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=body)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        log.warning(
            "instagram.send.transport_error channel_id=%s err=%s",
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
            "instagram.send.api_error channel_id=%s status=%s body=%s",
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
    mid = payload.get("message_id") if isinstance(payload, dict) else None
    if mid:
        message.source_id = str(mid)
        session.add(message)
        await session.flush()
    log.info(
        "instagram.send.ok channel_id=%s message_id=%s mid=%s",
        channel.id,
        message.id,
        mid,
    )
    return True


def _can_send(channel: InstagramChannel, message: Message, to_igsid: str) -> bool:
    if not channel.access_token:
        log.warning(
            "instagram.send.skip reason=missing_access_token channel_id=%s",
            channel.id,
        )
        return False
    if not to_igsid:
        log.warning(
            "instagram.send.skip reason=missing_igsid channel_id=%s message_id=%s",
            channel.id,
            message.id,
        )
        return False
    return True


async def send_text_message_instagram(
    session: AsyncSession,
    *,
    channel: InstagramChannel,
    message: Message,
    to_igsid: str,
) -> bool:
    """POST a text message to Meta's IG Graph endpoint."""
    if not _can_send(channel, message, to_igsid):
        return False
    body: dict[str, Any] = {
        "recipient": {"id": to_igsid},
        "message": {"text": message.content or ""},
    }
    # F21: buttons inside the message (a button template) replace the text.
    inside = (message.content_attributes or {}).get(buttons.KEY)
    if isinstance(inside, list) and inside:
        body["message"] = buttons.for_meta(message.content or "", inside)
    # F21: options shown as buttons under the text.
    options = (message.content_attributes or {}).get(quick_replies.KEY)
    if isinstance(options, list) and options:
        body["message"]["quick_replies"] = quick_replies.for_meta([str(o) for o in options])
    return await _post_send(session, channel=channel, message=message, body=body)


async def send_attachment_message_instagram(
    session: AsyncSession,
    *,
    channel: InstagramChannel,
    message: Message,
    to_igsid: str,
    attachment: Attachment,
) -> bool:
    """POST one attachment to Meta's IG Graph endpoint.

    Meta downloads ``payload.url`` itself, so the attachment is handed over
    as a signed, expiring public link — the object store is internal-only and
    the dashboard's proxy needs a session.
    """
    if not _can_send(channel, message, to_igsid):
        return False
    if attachment.id is None or not attachment.external_url:
        log.warning(
            "instagram.send.skip reason=attachment_without_blob channel_id=%s message_id=%s",
            channel.id,
            message.id,
        )
        return False

    # Imported lazily: the router imports models that import this module.
    from app.domains.conversations.attachments_router import (
        public_attachment_url,
    )

    body: dict[str, Any] = {
        "recipient": {"id": to_igsid},
        "message": {
            "attachment": {
                "type": _send_attachment_type(attachment.file_type_str),
                "payload": {"url": public_attachment_url(attachment.id)},
            }
        },
    }
    return await _post_send(session, channel=channel, message=message, body=body)


async def send_cards_instagram(
    session: AsyncSession,
    *,
    channel: InstagramChannel,
    message: Message,
    to_igsid: str,
) -> bool:
    """POST the message's cards (F21, a generic template) to Meta."""
    if not _can_send(channel, message, to_igsid):
        return False
    items = (message.content_attributes or {}).get(cards.KEY)
    if not isinstance(items, list) or not items:
        return False
    body: dict[str, Any] = {
        "recipient": {"id": to_igsid},
        "message": cards.for_meta(items),
    }
    return await _post_send(session, channel=channel, message=message, body=body)


@dataclass
class PrivateReplyResult:
    """Outcome of a private reply, plus what Meta tells us about it.

    ``recipient_igsid`` is the whole point of reading the response: a
    comment carries no IGSID, so this is the first moment we learn which
    contact the reply actually reached. ``message_id`` is the mid, which
    doubles as the dedupe key against the echo Meta may deliver later.
    """

    ok: bool
    recipient_igsid: str | None = None
    message_id: str | None = None
    # Meta's code, or "transport_error": it may have gone out.
    error_code: str | None = None
    error: str | None = None

    def __bool__(self) -> bool:
        return self.ok


async def send_products_instagram(
    session: AsyncSession,
    *,
    channel: InstagramChannel,
    message: Message,
    to_igsid: str,
) -> bool:
    """F21: the catalogue products of ``content_attributes["instagram_products"]``
    as Meta's product template; the message's own text (if any) first."""
    from app.domains.instagram import products

    spec = (message.content_attributes or {}).get(products.KEY) or {}
    intro = str(spec.get("body") or "").strip()
    if intro:
        await _post_send(
            session,
            channel=channel,
            message=message,
            body={"recipient": {"id": to_igsid}, "message": {"text": intro}},
        )
    template = products.for_meta(spec)
    if template is None:
        return False
    sent = await _post_send(
        session,
        channel=channel,
        message=message,
        body={"recipient": {"id": to_igsid}, "message": template},
    )
    # What this send says about the catalogue being on the account.
    from app.domains.instagram.graph import PRODUCT_NOT_ON_ACCOUNT_TEXT

    error = (message.content_attributes or {}).get("external_error")
    if sent or error == PRODUCT_NOT_ON_ACCOUNT_TEXT:
        await products.remember_link(session, channel.account_id, channel.instagram_id, sent)
    return sent


async def send_private_reply_instagram(
    *,
    channel: InstagramChannel,
    ig_comment_id: str,
    text: str,
    message: dict[str, Any] | None = None,
) -> PrivateReplyResult:
    """Answer a public comment with a private message.

    Meta's "private reply" is the same ``/me/messages`` send the DM path
    uses, addressed by ``comment_id`` instead of a user id — the person's
    IGSID is not known until they are in a thread, and this is what opens
    that thread. It is the mechanic behind "comentá X y te lo paso": the
    link arrives in the inbox rather than under the post, and the reply
    lands as a real conversation the team can continue. ``message`` is
    Meta's own, instead of the plain ``text`` (one with buttons).

    Deliberately does not go through ``_post_send``: there is no local
    Message row yet to stamp a mid onto — the caller mints one from the
    result. Never raises — a failed send is logged and reported. Trying
    again can't repeat it: Meta takes one per comment.
    """
    body: dict[str, Any] = {
        "recipient": {"comment_id": ig_comment_id},
        "message": message or {"text": text},
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(_api_url(channel), json=body)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        log.warning(
            "instagram.private_reply.transport_error comment=%s err=%s",
            ig_comment_id,
            type(exc).__name__,
        )
        return PrivateReplyResult(
            ok=False, error_code="transport_error", error=type(exc).__name__
        )
    if resp.status_code >= 400:
        log.warning(
            "instagram.private_reply.failed comment=%s status=%s body=%s",
            ig_comment_id,
            resp.status_code,
            resp.text[:300],
        )
        code, error = _extract_error(resp)
        return PrivateReplyResult(ok=False, error_code=code, error=error)
    try:
        payload = resp.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    # The send succeeded either way; a response we cannot parse costs us
    # the inbox record, not the reply.
    recipient = payload.get("recipient_id")
    mid = payload.get("message_id")
    return PrivateReplyResult(
        ok=True,
        recipient_igsid=str(recipient) if recipient else None,
        message_id=str(mid) if mid else None,
    )


__all__ = [
    "PrivateReplyResult",
    "send_attachment_message_instagram",
    "send_cards_instagram",
    "send_private_reply_instagram",
    "send_products_instagram",
    "send_text_message_instagram",
]
