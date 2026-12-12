"""Reactions on Instagram messages (F21, step 6).

* **Incoming**: Meta's ``message_reactions`` event names the message (``mid``)
  and the emoji, or ``unreact``. It lands on that message, never as a new
  one: ``content_attributes["reactions"]`` keeps one per side (``contact`` /
  ``business``), the same shape WhatsApp uses, so the bubble shows both.
* **Outgoing**: an agent reacts from the inbox. Meta takes any emoji with
  ``sender_action: react``; ``unreact`` takes it away.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.contacts.models import ContactInbox
from app.domains.conversations.events import MESSAGE_UPDATED, dispatcher
from app.domains.conversations.models import Conversation, Message
from app.domains.inboxes.models import Inbox, InstagramChannel

log = logging.getLogger(__name__)

EMOJI_MAX = 16  # one emoji, with its modifiers


async def _contact_igsid(session: AsyncSession, conversation: Conversation) -> str:
    ci = (
        await session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == conversation.contact_id,
                ContactInbox.inbox_id == conversation.inbox_id,
            )
        )
    ).first()
    return str(ci.source_id) if ci and ci.source_id else ""


def _with_reaction(message: Message, side: str, emoji: str) -> None:
    attrs = dict(message.content_attributes or {})
    reactions = dict(attrs.get("reactions") or {})
    if emoji:
        reactions[side] = emoji
    else:
        reactions.pop(side, None)
    attrs["reactions"] = reactions
    message.content_attributes = attrs


async def apply_incoming(
    session: AsyncSession, *, inbox: Inbox, event: dict[str, Any]
) -> Message | None:
    """Put a reaction Meta told us about on the message it names."""
    reaction = event.get("reaction")
    if not isinstance(reaction, dict) or not reaction.get("mid"):
        return None
    message = (
        await session.exec(
            select(Message).where(
                Message.inbox_id == inbox.id, Message.source_id == str(reaction["mid"])
            )
        )
    ).first()
    if message is None or (message.content_attributes or {}).get("deleted"):
        log.info("instagram.reaction.skip reason=no_message")
        return None
    conversation = await session.get(Conversation, message.conversation_id)
    if conversation is None:
        return None
    sender = str((event.get("sender") or {}).get("id") or "")
    # The contact is whoever the thread is with; anyone else reacting is
    # the account itself (from the phone, or our own send echoed back).
    side = (
        "contact"
        if sender and sender == await _contact_igsid(session, conversation)
        else "business"
    )
    emoji = (
        "" if reaction.get("action") == "unreact" else str(reaction.get("emoji") or "")[:EMOJI_MAX]
    )
    if reaction.get("action") != "unreact" and not emoji:
        emoji = "❤️" if reaction.get("reaction") == "love" else "👍"
    _with_reaction(message, side, emoji)
    session.add(message)
    await session.flush()
    await dispatcher.dispatch(session, MESSAGE_UPDATED, message=message)
    return message


async def send(
    session: AsyncSession, *, conversation: Conversation, message: Message, emoji: str
) -> Message:
    """React (or, with an empty emoji, take it back) from the account."""
    from app.domains.instagram.sender import _channel_api_url

    emoji = emoji.strip()[:EMOJI_MAX]
    inbox = await session.get(Inbox, conversation.inbox_id)
    if inbox is None or inbox.channel_type != "Channel::Instagram":
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Por ahora las reacciones solo se mandan en Instagram."},
        )
    if (
        not message.source_id
        or message.private
        or (message.content_attributes or {}).get("deleted")
    ):
        raise ChatwootHTTPException(
            status_code=422, detail={"message": "A este mensaje no se le puede reaccionar."}
        )
    channel = await session.get(InstagramChannel, inbox.channel_id)
    igsid = await _contact_igsid(session, conversation)
    if channel is None or not channel.access_token or not igsid:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Este canal de Instagram no puede mandar reacciones."},
        )
    payload: dict[str, Any] = {"message_id": message.source_id}
    if emoji:
        payload["reaction"] = emoji
    body = {
        "recipient": {"id": igsid},
        "sender_action": "react" if emoji else "unreact",
        "payload": payload,
    }
    url = await _channel_api_url(session, channel)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=body)
    except httpx.HTTPError as exc:
        raise ChatwootHTTPException(
            status_code=502, detail={"message": "No se pudo hablar con Instagram."}
        ) from exc
    if resp.status_code >= 400:
        from app.domains.instagram.graph import meta_error_text

        log.warning(
            "instagram.reaction.api_error status=%s body=%s", resp.status_code, resp.text[:300]
        )
        raise ChatwootHTTPException(
            status_code=502,
            detail={"message": f"Instagram no la aceptó: {meta_error_text(resp)}"},
        )
    _with_reaction(message, "business", emoji)
    session.add(message)
    await session.flush()
    await dispatcher.dispatch(session, MESSAGE_UPDATED, message=message)
    return message


__all__ = ["EMOJI_MAX", "apply_incoming", "send"]
