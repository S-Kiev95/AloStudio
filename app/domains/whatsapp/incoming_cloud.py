"""WhatsApp Cloud webhook payload processor.

Ported from:
  reference/chatwoot/app/services/whatsapp/incoming_message_base_service.rb
  reference/chatwoot/app/services/whatsapp/incoming_message_whatsapp_cloud_service.rb
  reference/chatwoot/app/services/whatsapp/incoming_message_service_helpers.rb

Given Meta's webhook payload (Cloud API v17+ shape) and the matching
:class:`WhatsappChannel`, this module:

  1. Walks every ``entry[].changes[].value.messages[]`` (the inbound
     messages bundle) + ``contacts[]`` (sender profile data). Changes on
     the ``messaging_handovers`` field go to
     :mod:`app.domains.whatsapp.business_agent` instead.
  2. Resolves each ``from`` (E.164 phone) to a :class:`Contact` —
     creating one when the number is new on this account, attaching
     the WhatsApp profile name when present.
  3. Resolves a :class:`ContactInbox` keyed by ``source_id == phone``
     (the dedup pivot Chatwoot's email/widget channels also follow).
  4. Creates / re-uses a :class:`Conversation` per ContactInbox —
     inbox-locked semantics from
     :func:`app.domains.conversations.service.create_conversation`.
  5. Inserts an incoming :class:`Message` with the parsed text body.
     Stamps ``source_id`` with Meta's WAMID so re-delivery (Meta
     occasionally fires a webhook twice) is idempotent.

Also handles ``statuses`` events (delivery / read / failed
confirmations) — looks up the existing message by WAMID and updates
its ``status`` enum + stashes any error code/title in
``content_attributes``.

Scope:
  * Text messages.
  * ``button`` / ``interactive`` reply text (Meta's rich-button replies).
  * Media (image / video / audio / document / sticker) — downloaded from
    the Graph API (:mod:`app.domains.whatsapp.media`) and stored as an
    :class:`Attachment`; the caption becomes the message content.
  * Location messages — stored as a coordinates attachment.
  * Contact cards — one ``contact`` attachment per phone, like Chatwoot's
    ``attach_contact``; the names become the text.
  * Reactions, edits and deletions — they land on the message they touch
    (:func:`_apply_change`), never as a new one.
  * Kinds the panel can't draw (a poll, a view-once photo: Meta's
    ``unsupported``) — stored with ``is_unsupported``, so the team sees
    that something came. Chatwoot drops them.
  * Status updates (sent / delivered / read / failed).
  * Idempotent re-delivery via WAMID lookup.

Deferred:
  * Ephemeral / ``request_welcome`` message types — Chatwoot explicitly
    drops these. We mirror.
  * Echoes of what the business sends from the WhatsApp Business app
    (``smb_message_echoes``), its history and contacts, for a number in
    coexistence: see :mod:`app.domains.whatsapp.coexistence`.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.contacts.models import Contact, ContactInbox
from app.domains.contacts.service import (
    ContactInboxBuilder,
    contact_snapshot,
    dispatch_contact_created,
    dispatch_contact_updated,
    find_contact,
)
from app.domains.conversations.ad_referral import (
    parse_whatsapp_referral,
    stamp_conversation,
)
from app.domains.conversations.events import (
    MESSAGE_STATUS_CHANGED,
    MESSAGE_UPDATED,
    dispatcher,
)
from app.domains.conversations.message_embeddings import MessageEmbedding
from app.domains.conversations.models import (
    MESSAGE_STATUS_DELIVERED,
    MESSAGE_STATUS_FAILED,
    MESSAGE_STATUS_READ,
    MESSAGE_STATUS_SENT,
    MESSAGE_TYPE_INCOMING,
    Attachment,
    Conversation,
    Message,
)
from app.domains.conversations.service import (
    NUMBER_OF_PERMITTED_ATTACHMENTS,
    ConversationBuilderParams,
    _AttachmentSpec,
    create_conversation,
    create_message,
    soft_delete_message,
)
from app.domains.conversations.service import (
    MessageBuilderParams as _MessageBuilderParams,
)
from app.domains.inboxes.models import Inbox, WhatsappChannel
from app.domains.whatsapp.media import delete_stored_media, download_and_store_media

# Media message types → our attachment ``file_type`` string (mirrors
# ``file_content_type``). Anything here carries a ``{id, mime_type, caption}``
# sub-object we download + attach; ``location`` is handled separately.
_MEDIA_FILE_TYPE: dict[str, str] = {
    "image": "image",
    "sticker": "image",
    "audio": "audio",
    "voice": "audio",
    "video": "video",
    "document": "file",
}

log = logging.getLogger(__name__)


# Message types we silently drop — Chatwoot's
# ``unprocessable_message_type?`` allow-list inverted, but for reactions (they
# go to the message they react to) and ``unsupported`` (a note says it came).
_UNPROCESSABLE_TYPES = frozenset({"ephemeral", "request_welcome"})

# Changes to a message already in the thread: they name the message they
# touch instead of bringing new content. Edits and deletions only come for a
# number in coexistence.
_CHANGE_TYPES = frozenset({"reaction", "edit", "revoke"})

# Meta status -> our integer enum.
_STATUS_MAP: dict[str, int] = {
    "sent": MESSAGE_STATUS_SENT,
    "delivered": MESSAGE_STATUS_DELIVERED,
    "read": MESSAGE_STATUS_READ,
    "failed": MESSAGE_STATUS_FAILED,
}


# ---------------------------------------------------------------------------
# Payload accessors
# ---------------------------------------------------------------------------
_TEMPLATE_FIELDS = frozenset({"message_template_status_update", "template_category_update"})
# Changes about one number's conversations. The last three only come for a
# number that also stays on the WhatsApp Business app (coexistence).
_MESSAGE_FIELDS = frozenset(
    {
        "messages",
        "messaging_handovers",
        "standby",
        "smb_message_echoes",
        "history",
        "smb_app_state_sync",
    }
)


def _changes(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Every ``(field, value)`` in a Cloud webhook payload.

    Meta can batch several entries and changes in one POST; each change
    names its ``field`` (``messages`` carries messages and statuses,
    ``messaging_handovers`` the Business Agent handoffs, ``standby`` what
    happens in a thread Meta Business Agent owns). A change with no field is
    treated as ``messages``; other fields are skipped by the caller.
    """
    out: list[tuple[str, dict[str, Any]]] = []
    for entry in (payload or {}).get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value")
            if isinstance(value, dict) and value:
                out.append((str(change.get("field") or "messages"), value))
    return out


def _message_text(message: dict[str, Any]) -> str:
    """Mirror ``message_content`` — text / button / interactive replies."""
    text = message.get("text")
    if isinstance(text, dict) and text.get("body"):
        return str(text["body"])
    button = message.get("button")
    if isinstance(button, dict) and button.get("text"):
        return str(button["text"])
    interactive = message.get("interactive")
    if isinstance(interactive, dict):
        for key in ("button_reply", "list_reply"):
            sub = interactive.get(key)
            if isinstance(sub, dict) and sub.get("title"):
                return str(sub["title"])
    name = message.get("name")
    if isinstance(name, dict) and name.get("formatted_name"):
        return str(name["formatted_name"])
    return ""


async def _build_media_attachments(
    *, channel: WhatsappChannel, msg: dict[str, Any], msg_type: str
) -> tuple[list[_AttachmentSpec], str | None]:
    """Build attachment specs for a media / location / contacts message.

    Returns ``(attachments, caption)``. Media types download + store the
    file (best-effort — a failed download still lands the message with its
    caption, just no attachment); ``location`` builds a coordinates
    attachment; ``contacts`` one card per phone. Mirrors ``attach_files`` /
    ``attach_location`` / ``attach_contact``.
    """
    if msg_type in _MEDIA_FILE_TYPE:
        payload = msg.get(msg_type)
        if not isinstance(payload, dict):
            return [], None
        caption = payload.get("caption")
        media_id = payload.get("id")
        if not media_id:
            return [], caption
        stored = await download_and_store_media(
            channel, account_id=channel.account_id, media_id=str(media_id)
        )
        if stored is None:
            return [], caption
        filename = payload.get("filename")
        return [
            _AttachmentSpec(
                file_type=_MEDIA_FILE_TYPE[msg_type],
                external_url=stored["external_url"],
                extension=stored["extension"],
                # A document keeps the name it was sent with.
                fallback_title=str(filename) if filename else None,
            )
        ], caption
    if msg_type == "contacts":
        return _contact_cards(msg)
    if msg_type == "location":
        loc = msg.get("location")
        if not isinstance(loc, dict):
            return [], None
        name, addr = loc.get("name"), loc.get("address")
        fallback = f"{name}, {addr}" if name else (addr or "")
        return [
            _AttachmentSpec(
                file_type="location",
                coordinates_lat=loc.get("latitude"),
                coordinates_long=loc.get("longitude"),
                fallback_title=fallback or None,
                external_url=loc.get("url"),
            )
        ], None
    return [], None


def _contact_cards(msg: dict[str, Any]) -> tuple[list[_AttachmentSpec], str | None]:
    """Shared contact cards: a ``contact`` attachment per phone, with the
    phone as its title and the name in ``meta`` (Chatwoot's
    ``attach_contact`` keys, plus the full name). The names are the text,
    for the conversation list and the search."""
    cards: list[_AttachmentSpec] = []
    names: list[str] = []
    for card in msg.get("contacts") or []:
        if not isinstance(card, dict):
            continue
        raw_name = card.get("name")
        name: dict[str, Any] = raw_name if isinstance(raw_name, dict) else {}
        full_name = name.get("formatted_name")
        if full_name:
            names.append(str(full_name))
        meta = {
            key: str(value)
            for key, value in (
                ("firstName", name.get("first_name")),
                ("lastName", name.get("last_name")),
                ("name", full_name),
            )
            if value
        }
        phones: list[str | None] = [
            str(p["phone"])
            for p in card.get("phones") or []
            if isinstance(p, dict) and p.get("phone")
        ]
        # A card without a phone still shows its name.
        for phone in phones or [None]:
            cards.append(_AttachmentSpec(file_type="contact", fallback_title=phone, meta=meta))
    # More cards than a message may hold would lose the whole message.
    return cards[:NUMBER_OF_PERMITTED_ATTACHMENTS], ", ".join(names) or None


def _contact_name_for(
    sender_phone: str, contacts_block: list[dict[str, Any]]
) -> str | None:
    """Find the WhatsApp profile name in the ``contacts`` block.

    Cloud payloads ship a parallel ``contacts`` array indexed by
    ``wa_id`` (== sender phone). We pluck the first matching entry's
    ``profile.name`` to use as the contact's display name.
    """
    if not contacts_block:
        return None
    for c in contacts_block:
        if not isinstance(c, dict):
            continue
        if c.get("wa_id") == sender_phone:
            profile = c.get("profile")
            if isinstance(profile, dict):
                name = profile.get("name")
                if name:
                    return str(name)
    return None


# ---------------------------------------------------------------------------
# Contact / conversation resolution
# ---------------------------------------------------------------------------
async def _find_or_create_contact(
    session: AsyncSession,
    *,
    account_id: int,
    phone_number: str,
    name: str | None,
) -> Contact:
    """Resolve a contact by phone — create one if the number is new."""
    existing = await find_contact(
        session,
        select(Contact).where(
            Contact.account_id == account_id,
            Contact.phone_number == phone_number,
        ),
        account_id=account_id,
        key=phone_number,
    )
    if existing is not None:
        # If we have a fresher profile name and the contact's name was
        # the placeholder phone, upgrade it. Mirrors Chatwoot's
        # ``set_contact_from_message`` behaviour where a new profile
        # name overrides the prior anonymous label.
        if name and (not existing.name or existing.name == phone_number):
            before = contact_snapshot(existing)
            existing.name = name
            session.add(existing)
            await session.flush()
            await dispatch_contact_updated(session, existing, before)
        return existing

    contact = Contact(
        account_id=account_id,
        phone_number=phone_number,
        name=name or phone_number,
    )
    session.add(contact)
    await session.flush()
    await session.refresh(contact)
    await dispatch_contact_created(session, contact)
    return contact


async def _find_or_create_conversation(
    session: AsyncSession,
    *,
    contact_inbox: ContactInbox,
) -> Conversation:
    """Re-use the most recent open conversation on this ContactInbox,
    else mint a fresh one.

    Chatwoot's ``set_conversation`` does the same: it picks the
    latest conversation whose ``status`` isn't ``resolved``, and
    only creates a new one when none exists.
    """
    latest = (
        await session.exec(
            select(Conversation)
            .where(Conversation.contact_inbox_id == contact_inbox.id)
            .order_by(Conversation.id.desc())
            .limit(1)
        )
    ).first()
    # Reopen even resolved conversations on inbound — matches the
    # Phase 4a post-create cascade for incoming messages, which the
    # MessageBuilder already runs for us via ``create_message``.
    if latest is not None:
        return latest
    return await create_conversation(
        session,
        contact_inbox=contact_inbox,
        params=ConversationBuilderParams(),
    )


# ---------------------------------------------------------------------------
# Status processor
# ---------------------------------------------------------------------------
async def _process_status(
    session: AsyncSession, *, account_id: int, status: dict[str, Any]
) -> Message | None:
    """Update a previously-sent message's status from Meta's status webhook.

    Mirrors ``update_message_with_status``. Meta sends the WAMID in
    ``status.id``; we look it up via ``Message.source_id``.
    """
    wamid = status.get("id")
    if not wamid:
        return None
    msg = (
        await session.exec(
            select(Message).where(
                Message.account_id == account_id,
                Message.source_id == wamid,
            )
        )
    ).first()
    if msg is None:
        return None

    new_status = _STATUS_MAP.get(str(status.get("status") or ""))
    if new_status is None:
        return None
    changed = msg.status != new_status
    msg.status = new_status
    if new_status == MESSAGE_STATUS_FAILED:
        errors = status.get("errors") or []
        if errors and isinstance(errors[0], dict):
            err = errors[0]
            ca = dict(msg.content_attributes or {})
            ca["external_error"] = (
                f"{err.get('code')}: {err.get('title')}"
            )
            msg.content_attributes = ca
    session.add(msg)
    await session.flush()
    if changed:
        await dispatcher.dispatch(session, MESSAGE_STATUS_CHANGED, message=msg)
    if new_status == MESSAGE_STATUS_FAILED:
        errors = status.get("errors") or []
        if errors and isinstance(errors[0], dict):
            from app.domains.campaigns.opt_out import mark_from_meta

            try:
                await mark_from_meta(session, msg, str(errors[0].get("code")))
            except Exception:
                log.exception("whatsapp.status.opt_out_failed message=%s", msg.id)
    if status.get("pricing"):
        from app.domains.usage.whatsapp import record_message_pricing

        await record_message_pricing(session, message=msg, status=status)
    return msg


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
async def process_cloud_webhook(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    payload: dict[str, Any],
) -> list[Message]:
    """Convert one Meta Cloud webhook payload to Message rows.

    Returns the list of messages that were created or updated. Empty
    list is fine (statuses-only update, unprocessable message type,
    duplicate WAMID, etc).
    """
    out: list[Message] = []
    changes = _changes(payload)
    for field, value in changes:
        if field in _TEMPLATE_FIELDS:
            # Meta approved, rejected or paused a template, or changed its
            # category: keep the cached copy in step (F5). These changes are
            # about the business account, not about a number.
            from app.domains.whatsapp.templates import apply_template_update

            await apply_template_update(
                session, channel=channel, field=field, value=value
            )
            continue
        if field == "calls":
            # A customer calling the number, or the end of a call (F7).
            if _for_channel(value, channel):
                from app.domains.calls.whatsapp import process_calls_value

                await process_calls_value(session, channel=channel, inbox=inbox, value=value)
            continue
        if field not in _MESSAGE_FIELDS:
            continue
        if not _for_channel(value, channel):
            log.info(
                "whatsapp.inbound.skip reason=other_number field=%s channel_id=%s",
                field,
                channel.id,
            )
            continue
        if len(changes) == 1:
            out.extend(
                await _process_change(
                    session, channel=channel, inbox=inbox, field=field, value=value
                )
            )
            continue
        # A savepoint per change, so one that fails rolls back alone and
        # the rest of the batch still lands.
        try:
            async with session.begin_nested():
                out.extend(
                    await _process_change(
                        session,
                        channel=channel,
                        inbox=inbox,
                        field=field,
                        value=value,
                    )
                )
        except Exception:
            log.exception(
                "whatsapp.inbound.change_failed field=%s channel_id=%s",
                field,
                channel.id,
            )
    return out


async def _process_change(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    field: str,
    value: dict[str, Any],
) -> list[Message]:
    if field == "messaging_handovers":
        # Meta Business Agent handing a conversation to / from us.
        from app.domains.whatsapp.business_agent import process_handover_value

        await process_handover_value(
            session, channel=channel, inbox=inbox, value=value
        )
        return []
    if field == "standby":
        return await _process_standby(session, channel=channel, inbox=inbox, value=value)
    if field == "smb_message_echoes":
        return await _process_app_echoes(session, channel=channel, inbox=inbox, value=value)
    if field == "history":
        from app.domains.whatsapp.coexistence import import_history

        return await import_history(session, channel=channel, inbox=inbox, value=value)
    if field == "smb_app_state_sync":
        from app.domains.whatsapp.coexistence import sync_contacts

        await sync_contacts(session, channel=channel, value=value)
        return []
    return await _process_value(session, channel=channel, inbox=inbox, value=value)


async def _process_app_echoes(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    value: dict[str, Any],
) -> list[Message]:
    """What the business answered from the WhatsApp Business app on its phone
    (coexistence). Kept like an agent's reply, never sent again."""
    out: list[Message] = []
    echoes = value.get("message_echoes")
    for echo in echoes if isinstance(echoes, list) else []:
        if not isinstance(echo, dict):
            continue
        # Same shape as a sent message; _store_echo reads it under "message".
        stored = await _store_echo(
            session, channel=channel, inbox=inbox, echo={"id": echo.get("id"), "message": echo}
        )
        if stored is not None:
            out.append(stored)
    return out


async def _process_standby(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    value: dict[str, Any],
) -> list[Message]:
    """A thread Meta Business Agent owns, so the team can read along. The
    customer's messages and the receipts have the usual shape, one level down;
    the agent's replies come as ``message_echoes``."""
    standby = value.get("standby")
    if not isinstance(standby, dict):
        return []
    out = await _process_value(session, channel=channel, inbox=inbox, value=standby)
    echoes = standby.get("message_echoes")
    for echo in echoes if isinstance(echoes, list) else []:
        if isinstance(echo, dict):
            stored = await _store_echo(session, channel=channel, inbox=inbox, echo=echo)
            if stored is not None:
                out.append(stored)
    if standby.get("messages") or standby.get("message_echoes"):
        from app.domains.whatsapp.business_agent import note_standby_means_ai_owner

        for conversation_id in {m.conversation_id for m in out}:
            conversation = await session.get(Conversation, conversation_id)
            if conversation is not None:
                await note_standby_means_ai_owner(session, conversation=conversation)
    return out


def _echo_text(message: dict[str, Any]) -> str | None:
    """An echo is the request as it was sent, not the rendered message: its
    text, a media message's caption, or ``None`` when it has neither."""
    msg_type = str(message.get("type") or "")
    content = message.get(msg_type)
    if isinstance(content, dict):
        for found in (
            content.get("body"),
            content.get("caption"),
            (content.get("body") or {}).get("text")
            if isinstance(content.get("body"), dict)
            else None,
        ):
            if isinstance(found, str) and found:
                return found
    return None


def _changed_message_id(msg: dict[str, Any]) -> str | None:
    """The WAMID a reaction, an edit or a deletion is about."""
    msg_type = str(msg.get("type") or "")
    body = msg.get(msg_type)
    if not isinstance(body, dict):
        return None
    found = body.get("message_id") if msg_type == "reaction" else body.get("original_message_id")
    return str(found) if found else None


async def _apply_change(
    session: AsyncSession,
    *,
    inbox: Inbox,
    msg: dict[str, Any],
    side: str,
    quiet: bool = False,
) -> Message | None:
    """A reaction, an edit or a deletion lands on the message it names,
    never as a new message: no reply from the AI, no reopened conversation.
    ``side`` is who did it, ``contact`` or ``business``: each keeps its own
    reaction, and only who sent a message edits or deletes it. Skipped when
    that message isn't in the inbox or is already deleted. ``quiet`` (an
    imported history) tells the panel nothing."""
    original_id = _changed_message_id(msg)
    if original_id is None:
        return None
    original = (
        await session.exec(
            select(Message).where(
                Message.inbox_id == inbox.id, Message.source_id == original_id
            )
        )
    ).first()
    msg_type = msg.get("type")
    if original is None:
        log.info("whatsapp.inbound.skip reason=change_without_message type=%s", msg_type)
        return None
    attrs = dict(original.content_attributes or {})
    theirs = (original.message_type == MESSAGE_TYPE_INCOMING) == (side == "contact")
    if attrs.get("deleted") or (msg_type != "reaction" and not theirs):
        # A late edit must not bring a deleted text back.
        log.info("whatsapp.inbound.skip reason=change_not_allowed type=%s", msg_type)
        return None
    if msg_type == "revoke":
        # Its files go too, as when the panel deletes a message or the
        # sender takes one back on Instagram; the row keeps the thread's order.
        attachments = await session.exec(
            select(Attachment).where(Attachment.message_id == original.id)
        )
        for attachment in attachments.all():
            if attachment.external_url:
                await delete_stored_media(attachment.external_url)
            await session.delete(attachment)
        original = await soft_delete_message(session, message=original, deleted_content="")
    elif msg_type == "edit":
        edited = (msg.get("edit") or {}).get("message")
        edited = edited if isinstance(edited, dict) else {}
        text = _message_text(edited) or _echo_text(edited)
        if not text:
            return None
        original.content = text
        original.processed_message_content = text
        original.content_attributes = {**attrs, "edited": True}
        # The meaning search reads the new text: its loop makes a new vector.
        await session.exec(
            delete(MessageEmbedding).where(MessageEmbedding.message_id == original.id)  # type: ignore[arg-type]
        )
    else:
        reactions = dict(attrs.get("reactions") or {})
        emoji = (msg.get("reaction") or {}).get("emoji")
        if emoji:
            reactions[side] = str(emoji)
        else:
            reactions.pop(side, None)  # Taken back.
        original.content_attributes = {**attrs, "reactions": reactions}
    session.add(original)
    await session.flush()
    if not quiet:
        await dispatcher.dispatch(session, MESSAGE_UPDATED, message=original)
    return original


async def _store_echo(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    echo: dict[str, Any],
) -> Message | None:
    """Keep the agent's reply in the conversation. ``external_echo`` tells
    the message cascade it already went out: sending it would answer twice."""
    wamid = echo.get("id")
    message = echo.get("message")
    if not wamid or not isinstance(message, dict) or not message.get("to"):
        return None
    if message.get("type") in _CHANGE_TYPES:
        return await _apply_change(session, inbox=inbox, msg=message, side="business")
    already = (
        await session.exec(
            select(Message.id).where(
                Message.account_id == channel.account_id,
                Message.source_id == wamid,
            )
        )
    ).first()
    if already is not None:
        return None
    to = str(message["to"])
    phone = to if to.startswith("+") else f"+{to}"
    contact = await _find_or_create_contact(
        session, account_id=channel.account_id, phone_number=phone, name=phone
    )
    contact_inbox = await ContactInboxBuilder(
        session=session, contact=contact, inbox=inbox, source_id=phone
    ).perform()
    conversation = await _find_or_create_conversation(session, contact_inbox=contact_inbox)
    from app.domains.whatsapp.business_agent import mark_ai_owner_if_unknown

    if mark_ai_owner_if_unknown(conversation, channel):
        session.add(conversation)
    # A photo, a file or a contact sent from the phone comes like an
    # incoming one: the media id to download, the card to keep.
    attachments, caption = await _build_media_attachments(
        channel=channel, msg=message, msg_type=str(message.get("type") or "")
    )
    text = _echo_text(message) or caption
    attrs: dict[str, Any] = {"external_echo": True}
    if not text and not attachments:
        # A poll, say: the panel says something went out.
        attrs["is_unsupported"] = True
    try:
        async with session.begin_nested():
            return await create_message(
                session,
                conversation=conversation,
                params=_MessageBuilderParams(
                    content=text,
                    message_type="outgoing",
                    source_id=str(wamid),
                    attachments=attachments or None,
                    content_attributes=attrs,
                ),
                user_id=None,
            )
    except IntegrityError:
        log.info("whatsapp.inbound.skip reason=duplicate_race wamid=%s", wamid)
        return None


def _named_number(value: dict[str, Any]) -> str | None:
    """The ``phone_number_id`` a change is about, if it names one.

    Messages name the number in ``metadata``; handovers in ``recipient``.
    """
    for key in ("metadata", "recipient"):
        node = value.get(key)
        if isinstance(node, dict) and node.get("phone_number_id"):
            return str(node.get("phone_number_id"))
    return None


def payloads_by_number(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Split a Cloud payload by the ``phone_number_id`` each change names.

    For the app-level webhook (``/webhooks/whatsapp``): with one Meta app
    for every client, Meta batches the changes of many numbers, from many
    accounts, in one POST. Each part keeps only that number's changes.
    Changes that name no number can't be routed and are left out.
    """
    out: dict[str, dict[str, Any]] = {}
    for entry in (payload or {}).get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value")
            number = _named_number(value) if isinstance(value, dict) else None
            if number is None:
                continue
            part = out.setdefault(
                number,
                {**{k: v for k, v in payload.items() if k != "entry"}, "entry": []},
            )
            part["entry"].append(
                {**{k: v for k, v in entry.items() if k != "changes"}, "changes": [change]}
            )
    return out


def _for_channel(value: dict[str, Any], channel: WhatsappChannel) -> bool:
    """Several numbers can share one callback URL, and Meta batches their
    changes; a change naming another ``phone_number_id`` isn't ours."""
    named = _named_number(value)
    if not named:
        return True
    cfg = channel.provider_config or {}
    ours = cfg.get("phone_number_id") if isinstance(cfg, dict) else None
    # A channel that doesn't know its own number id can't claim a change
    # that names one: it could be another account's number.
    return bool(ours) and str(named) == str(ours)


async def process_360dialog_webhook(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    payload: dict[str, Any],
) -> list[Message]:
    """Convert one 360dialog webhook payload to Message rows.

    Mirrors Rails' ``Whatsapp::IncomingMessageService`` (which is just
    ``IncomingMessageBaseService`` with no overrides — 360dialog ships
    the value object at the top level instead of wrapping it in
    ``entry[0].changes[0].value`` like Cloud).

    Otherwise the inner shape (``messages``, ``statuses``, ``contacts``)
    is identical, so we share :func:`_process_value` with the Cloud
    branch.
    """
    if not isinstance(payload, dict):
        return []
    return await _process_value(
        session, channel=channel, inbox=inbox, value=payload
    )


async def _process_value(
    session: AsyncSession,
    *,
    channel: WhatsappChannel,
    inbox: Inbox,
    value: dict[str, Any],
) -> list[Message]:
    """Shared inner — works on the unwrapped value dict that both
    Cloud (after ``entry[0].changes[0].value`` peel) and 360dialog
    (already at the top level) expose."""
    out: list[Message] = []

    # Status events get processed first — they reference messages we
    # already have, no contact / conversation resolution needed.
    statuses = value.get("statuses") or []
    if isinstance(statuses, list):
        for st in statuses:
            if not isinstance(st, dict):
                continue
            updated = await _process_status(
                session, account_id=channel.account_id, status=st
            )
            if updated is not None:
                out.append(updated)

    messages = value.get("messages") or []
    if not isinstance(messages, list) or not messages:
        return out

    contacts_block = value.get("contacts") or []

    for msg in messages:
        if not isinstance(msg, dict):
            continue
        msg_type = msg.get("type")
        if msg_type in _UNPROCESSABLE_TYPES:
            continue
        if msg_type in _CHANGE_TYPES:
            changed = await _apply_change(session, inbox=inbox, msg=msg, side="contact")
            if changed is not None:
                out.append(changed)
            continue

        wamid = msg.get("id")
        if not wamid:
            continue

        # Idempotent: skip if we've already ingested this WAMID.
        already = (
            await session.exec(
                select(Message.id).where(
                    Message.account_id == channel.account_id,
                    Message.source_id == wamid,
                )
            )
        ).first()
        if already is not None:
            log.info(
                "whatsapp.inbound.skip reason=duplicate wamid=%s", wamid
            )
            continue

        sender_phone = str(msg.get("from") or "")
        if not sender_phone:
            continue

        # Chatwoot stores the phone with a leading ``+`` even though
        # WhatsApp transmits the bare ``wa_id``. We mirror that.
        normalized_phone = (
            sender_phone if sender_phone.startswith("+")
            else f"+{sender_phone}"
        )
        profile_name = _contact_name_for(sender_phone, contacts_block)

        contact = await _find_or_create_contact(
            session,
            account_id=channel.account_id,
            phone_number=normalized_phone,
            name=profile_name,
        )
        contact_inbox = await ContactInboxBuilder(
            session=session,
            contact=contact,
            inbox=inbox,
            source_id=normalized_phone,
        ).perform()
        conversation = await _find_or_create_conversation(
            session, contact_inbox=contact_inbox
        )
        # On a number answered by Meta Business Agent, Meta routes new
        # conversations to the AI first.
        from app.domains.whatsapp.business_agent import mark_ai_owner_if_unknown

        if mark_ai_owner_if_unknown(conversation, channel):
            session.add(conversation)
        # Ad attribution — present only when the person arrived from a
        # click-to-WhatsApp ad. Stamped before the message is created so the
        # conversation is already attributed when listeners fan out.
        if stamp_conversation(conversation, parse_whatsapp_referral(msg)):
            session.add(conversation)
            from app.domains.crm.origin import stamp_from_referral

            await stamp_from_referral(session, conversation)

        body = _message_text(msg)
        attachments, media_caption = await _build_media_attachments(
            channel=channel, msg=msg, msg_type=str(msg_type)
        )
        # A cart sent from the catalogue: items matched to our products.
        order_attrs: dict[str, Any] | None = None
        if msg_type == "order":
            from app.domains.whatsapp.catalog import order_from_message

            order = await order_from_message(
                session, account_id=channel.account_id, msg=msg
            )
            if order is not None:
                body, order_attrs = order
        # The customer's answer to "can we call you?" (F7).
        call_attrs: dict[str, Any] | None = None
        if msg_type == "interactive":
            from app.domains.calls.whatsapp import permission_reply

            reply = permission_reply(msg)
            if reply is not None:
                body, call_attrs = reply
        # A tap on a poll's button or list row, or on the quick-reply button
        # of a template that carried a poll (F20).
        poll_attrs: dict[str, Any] | None = None
        if msg_type in ("interactive", "button") and call_attrs is None:
            from app.domains.polls.service import answer_from_message

            answer = answer_from_message(msg)
            if answer is not None:
                body, poll_attrs = answer
        # A tap on any other button or list row of ours (a flow's, F25).
        tap_attrs: dict[str, Any] | None = None
        if msg_type == "interactive" and call_attrs is None and poll_attrs is None:
            from app.domains.whatsapp.buttons import tap_from_message

            tap_attrs = tap_from_message(msg)
        # A finished form (F20): Meta's ``nfm_reply`` with the answers.
        form_attrs: dict[str, Any] | None = None
        if msg_type == "interactive" and call_attrs is None and poll_attrs is None:
            from app.domains.forms.service import response_from_message

            response = await response_from_message(
                session, account_id=channel.account_id, msg=msg
            )
            if response is not None:
                body, form_attrs = response
        content_attributes = order_attrs or call_attrs or poll_attrs or form_attrs or tap_attrs
        if not (body or media_caption or attachments or content_attributes):
            # Nothing the panel can draw (a poll, a view-once photo, a Flows
            # reply, a file that didn't download): a note says something came.
            content_attributes = {"is_unsupported": True}
        try:
            # A savepoint, so losing the race below rolls back only this
            # insert and the session stays usable for the request's commit.
            async with session.begin_nested():
                inserted = await create_message(
                    session,
                    conversation=conversation,
                    params=_MessageBuilderParams(
                        # For media, content is the caption (mirrors
                        # ``@message.content ||= attachment_payload[:caption]``).
                        content=body or media_caption,
                        message_type="incoming",
                        source_id=str(wamid),
                        attachments=attachments or None,
                        content_attributes=content_attributes,
                    ),
                    user_id=None,
                )
        except IntegrityError:
            # The duplicate check above passed and the row still collided:
            # Meta delivered the same WAMID twice in parallel and the other
            # request committed in between. Already stored, not an error.
            log.info(
                "whatsapp.inbound.skip reason=duplicate_race wamid=%s", wamid
            )
            continue
        except Exception:
            log.exception(
                "whatsapp.inbound.create_message_failed wamid=%s", wamid
            )
            continue
        if order_attrs is not None:
            from app.domains.whatsapp.catalog import open_opportunity_for_order

            await open_opportunity_for_order(
                session, message=inserted, conversation=conversation
            )
        if poll_attrs is not None:
            from app.domains.polls.service import record_answer

            await record_answer(session, message=inserted, conversation=conversation)
        if form_attrs is not None:
            from app.domains.forms.service import record_response

            await record_response(session, message=inserted, conversation=conversation)
        out.append(inserted)

    return out


__all__ = ["process_cloud_webhook"]
