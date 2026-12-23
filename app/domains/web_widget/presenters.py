"""What a visitor of the customer's site gets of a conversation (F22).

Deliberately not the dashboard's presenters: those carry the last private
note, the labels, the assignee and the contact's whole record, and this goes
to the browser of anyone who opens the chat. Here is only what the window
shows: the text, who wrote it and the files.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.agent_bots.models import AGENT_BOT_TYPE_AI, AgentBot
from app.domains.conversations.models import (
    CONTENT_TYPE_INPUT_CSAT,
    CONTENT_TYPE_VOICE_CALL,
    MESSAGE_TYPE_ACTIVITY,
    SENDER_TYPE_AGENT_BOT,
    SENDER_TYPE_USER,
    Attachment,
    Conversation,
    Message,
    conversation_status_to_str,
    file_type_to_str,
)
from app.domains.users.models import User

# A chat left open all day keeps showing its files.
ATTACHMENT_LINK_SECONDS = 24 * 60 * 60

# Who wrote each message of the business: ``(sender_type, sender_id)``.
Senders = dict[tuple[str | None, int | None], dict[str, str]]


def visible_to_visitor(message: Message) -> bool:
    """Not the team's notes or the activity lines, nor the satisfaction
    survey, which their window can't answer."""
    return (
        not message.private
        and message.message_type != MESSAGE_TYPE_ACTIVITY
        and message.content_type != CONTENT_TYPE_INPUT_CSAT
    )


def sender_for_visitor(sender: User | AgentBot) -> dict[str, str]:
    """A name and whether it is a person or an AI (the visitor has the right
    to know); never the id, the email or the status."""
    if isinstance(sender, AgentBot):
        kind = "ai" if sender.bot_type == AGENT_BOT_TYPE_AI else "bot"
        return {"type": kind, "name": sender.name or ""}
    return {"type": "agent", "name": sender.public_name}


async def senders_for_visitor(session: AsyncSession, messages: list[Message]) -> Senders:
    """The people and bots behind these messages, in one query of each."""
    senders: Senders = {}
    for kind, model in ((SENDER_TYPE_USER, User), (SENDER_TYPE_AGENT_BOT, AgentBot)):
        ids = {m.sender_id for m in messages if m.sender_type == kind and m.sender_id}
        if ids:
            rows = (await session.exec(select(model).where(col(model.id).in_(ids)))).all()
            senders |= {(kind, row.id): sender_for_visitor(row) for row in rows}
    return senders


def _attachment(att: Attachment) -> dict[str, Any]:
    from app.domains.conversations.attachments_router import public_attachment_url

    assert att.id is not None
    return {
        "id": att.id,
        "file_type": file_type_to_str(att.file_type),
        "name": att.fallback_title or "",
        # Signed: the panel's own link needs a session.
        "url": public_attachment_url(att.id, ttl_seconds=ATTACHMENT_LINK_SECONDS),
    }


def present_visitor_message(
    message: Message, *, senders: Senders | None = None, echo_id: str | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": message.id,
        "content": message.content or "",
        "message_type": message.message_type,
        "created_at": int(message.created_at.timestamp()) if message.created_at else None,
        "sender": (senders or {}).get((message.sender_type, message.sender_id)),
        "attachments": [_attachment(a) for a in message.attachments if a.external_url],
    }
    if message.content_type == CONTENT_TYPE_VOICE_CALL:
        # That they talked and for how long; what was said is the team's.
        data = (message.content_attributes or {}).get("data") or {}
        body["content"] = ""
        body["call"] = {"status": data.get("status"), "seconds": data.get("duration")}
    if echo_id:
        body["echo_id"] = echo_id
    return body


def present_visitor_conversation(conversation: Conversation) -> dict[str, Any]:
    seen_at = conversation.contact_last_seen_at
    return {
        "status": conversation_status_to_str(conversation.status),
        "contact_last_seen_at": int(seen_at.timestamp()) if seen_at else None,
    }


__all__ = [
    "Senders",
    "present_visitor_conversation",
    "present_visitor_message",
    "sender_for_visitor",
    "senders_for_visitor",
    "visible_to_visitor",
]
