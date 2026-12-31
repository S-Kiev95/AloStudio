"""Instagram DM webhook payload processor.

Ported from:
  reference/chatwoot/app/jobs/webhooks/instagram_events_job.rb
  (the standalone Channel::Instagram path; the legacy FB-page-IG
   branch lives in a follow-up sub-phase).

Walks Meta's IG webhook payload + creates Contact + ContactInbox +
Conversation + Message rows. The shape matches Messenger's
``entry[].messaging[]`` array but ``entry.id`` identifies the IG
Business account (not a Facebook page) and contacts are keyed by
Instagram Scoped User Id (IGSID).

Payload shape:

    {
      "object": "instagram",
      "entry": [
        {
          "id": "<INSTAGRAM_ID>",
          "messaging": [
            {
              "sender":    {"id": "<IGSID>"},
              "recipient": {"id": "<INSTAGRAM_ID>"},
              "timestamp": <ms>,
              "message":   {"mid": "<MID>", "text": "..."}
            }
          ]
        }
      ]
    }

Scope:
  * Text messages.
  * Media attachments — ``message.attachments[]`` (image / video / audio /
    file / share / story_mention / ig_reel / ig_post / ig_story) fetched
    from the signed CDN URL Meta puts in the payload
    (:mod:`app.domains.instagram.media`) and hung off the message as
    :class:`Attachment` rows. Reels keep the permalink instead (Meta sends
    a webpage, not a video).
  * ``message.is_echo`` — agent replied via the IG mobile app.
  * ``message.is_deleted`` — the sender unsent the message.
    Stamped as outgoing with ``sender_id=None``, mirroring 5d.3.
  * Idempotent on Meta's ``mid`` via ``messages.source_id``.
  * Read events (``messaging.read.mid``) update the Message status.

Deferred:
  * The Graph round-trips Rails makes to enrich story/post attachments
    (``fetch_story_link`` / ``fetch_ig_story_link`` / ``fetch_ig_post_link``
    stamp ``content_attributes[:image_type]`` + a human-readable body). We
    attach the media with the right ``file_type`` but skip the extra calls.
  * ``update_attachment_file_type`` — Rails re-derives ``share`` /
    ``story_mention`` into a concrete type from the downloaded content-type.
  * Reactions — F21, :mod:`app.domains.instagram.reactions`.
  * Postbacks — same as Messenger. Quick replies are read (F21).
  * Watermark-based bulk read (``messaging.read.watermark`` to mark
    every message before T as read).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.contacts.avatar import enqueue_first_fetch
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.contacts.service import (
    ContactInboxBuilder,
    dispatch_contact_created,
    find_contact,
)
from app.domains.conversations.ad_referral import (
    parse_messenger_referral,
    stamp_conversation,
)
from app.domains.conversations.events import MESSAGE_STATUS_CHANGED, dispatcher
from app.domains.conversations.models import (
    MESSAGE_STATUS_READ,
    MESSAGE_TYPE_OUTGOING,
    Attachment,
    Conversation,
    Message,
)
from app.domains.conversations.service import (
    ConversationBuilderParams,
    _AttachmentSpec,
    create_conversation,
    create_message,
    soft_delete_message,
)
from app.domains.conversations.service import (
    MessageBuilderParams as _MessageBuilderParams,
)
from app.domains.inboxes.models import (
    CHANNEL_TYPE_INSTAGRAM,
    Inbox,
    InstagramChannel,
)
from app.domains.instagram import buttons, quick_replies
from app.domains.instagram.graph import fetch_contact_name, graph_host
from app.domains.instagram.media import (
    delete_stored_ig_media,
    download_and_store_ig_media,
)

log = logging.getLogger(__name__)

# What a message says from the moment its sender unsends it.
UNSENT_CONTENT = "El remitente anuló este mensaje."


# ---------------------------------------------------------------------------
# Attachments — mirrors ``Messages::Messenger::MessageBuilder``
# ---------------------------------------------------------------------------
# Types dropped outright (Rails' ``unsupported_file_type?``).
_IG_UNSUPPORTED_TYPES = frozenset({"template", "unsupported_type", "ephemeral"})

# Meta sends a couple of aliases that aren't our enum names
# (Rails' ``FACEBOOK_FILE_TYPE_MAP``).
_IG_TYPE_ALIASES: dict[str, str] = {"reel": "ig_reel"}

# Types that carry a file we fetch. Matches Rails' ``attachment_params``
# allow-list. ``location`` / ``fallback`` are handled separately below —
# they have no file to download.
_IG_ATTACHABLE = frozenset(
    {
        "image",
        "file",
        "audio",
        "video",
        "share",
        "story_mention",
        "ig_reel",
        "ig_post",
        "ig_story",
    }
)


def _ig_attachment_url(raw_type: str, payload: dict[str, Any]) -> str | None:
    """``payload.url`` — except ``ig_story``, which carries
    ``story_media_url`` (Rails' ``file_type_params``)."""
    key = "story_media_url" if raw_type == "ig_story" else "url"
    url = payload.get(key)
    return str(url) if url else None


def _all_ig_attachments_unsupported(message_block: dict[str, Any]) -> bool:
    """Rails' ``all_unsupported_files?`` — every attachment is a type we
    drop, so a text-less message would only make an empty row."""
    raw = message_block.get("attachments") or []
    if not isinstance(raw, list) or not raw:
        return False
    types = {str(a.get("type") or "") for a in raw if isinstance(a, dict)}
    return bool(types) and types <= _IG_UNSUPPORTED_TYPES


async def _build_ig_attachments(
    *, account_id: int, message_block: dict[str, Any], mid: str
) -> tuple[list[_AttachmentSpec], str | None]:
    """Build the specs for a DM's ``message.attachments[]``.

    Returns ``(specs, content_fallback)``. ``content_fallback`` carries a
    reel's permalink: Meta sends those as a facebook.com webpage URL rather
    than a video file, so Rails skips the download and stamps the link as
    the body (``update_facebook_reel_content``).

    Each download is best-effort — a failed fetch still lands the message,
    just without that attachment.
    """
    raw_attachments = message_block.get("attachments") or []
    if not isinstance(raw_attachments, list):
        return [], None

    specs: list[_AttachmentSpec] = []
    content_fallback: str | None = None

    for index, att in enumerate(raw_attachments):
        if not isinstance(att, dict):
            continue
        raw_type = str(att.get("type") or "")
        if not raw_type or raw_type in _IG_UNSUPPORTED_TYPES:
            continue
        payload = att.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        file_type = _IG_TYPE_ALIASES.get(raw_type, raw_type)

        # Location carries coordinates, not a file. Note Rails reads ``url``
        # and ``title`` off the *attachment*, not its payload
        # (``location_params``).
        if file_type == "location":
            coords = payload.get("coordinates")
            if not isinstance(coords, dict):
                continue
            specs.append(
                _AttachmentSpec(
                    file_type="location",
                    coordinates_lat=coords.get("lat"),
                    coordinates_long=coords.get("long"),
                    fallback_title=att.get("title"),
                    external_url=att.get("url"),
                )
            )
            continue

        # A link share with nothing to download (``fallback_params``).
        if file_type == "fallback":
            specs.append(
                _AttachmentSpec(
                    file_type="fallback",
                    fallback_title=att.get("title"),
                    external_url=att.get("url"),
                )
            )
            continue

        if file_type not in _IG_ATTACHABLE:
            # Meta keeps adding shapes; surface them instead of silently
            # minting an empty message.
            log.info(
                "instagram.inbound.unhandled_attachment type=%s mid=%s",
                raw_type,
                mid,
            )
            continue

        url = _ig_attachment_url(raw_type, payload)
        if not url:
            continue

        if raw_type == "reel":
            # Downloading a reel URL yields HTML, not video.
            content_fallback = content_fallback or url
            specs.append(_AttachmentSpec(file_type=file_type, external_url=url))
            continue

        stored = await download_and_store_ig_media(
            account_id=account_id, url=url, key_hint=f"{mid}:{index}"
        )
        if stored is None:
            continue
        specs.append(
            _AttachmentSpec(
                file_type=file_type,
                external_url=stored["external_url"],
                extension=stored["extension"],
            )
        )
    return specs, content_fallback


STORY_REPLY_KEY = "story_reply"


async def _story_reply(
    *, account_id: int, message_block: dict[str, Any], mid: str
) -> tuple[dict[str, Any] | None, _AttachmentSpec | None]:
    """``(content_attributes["story_reply"], the story's copy)`` for a reply
    to a story (``message.reply_to.story``), or ``(None, None)``. A story
    already gone, or that can't be fetched, is still named as one."""
    reply_to = message_block.get("reply_to")
    story = reply_to.get("story") if isinstance(reply_to, dict) else None
    if not isinstance(story, dict):
        return None, None
    info: dict[str, Any] = {"id": str(story.get("id") or "")}
    url = str(story.get("url") or "")
    stored = (
        await download_and_store_ig_media(account_id=account_id, url=url, key_hint=f"{mid}:story")
        if url
        else None
    )
    if stored is None:
        info["unavailable"] = True
        return info, None
    return info, _AttachmentSpec(
        file_type="ig_story",
        external_url=stored["external_url"],
        extension=stored["extension"],
    )


# ---------------------------------------------------------------------------
# Channel resolution
# ---------------------------------------------------------------------------
async def _resolve_channel(
    session: AsyncSession, *, instagram_id: str
) -> tuple[InstagramChannel, Inbox] | None:
    """Look up the InstagramChannel + Inbox by IG id."""
    channel = (
        await session.exec(
            select(InstagramChannel).where(InstagramChannel.instagram_id == instagram_id)
        )
    ).first()
    if channel is None:
        return None
    inbox = (
        await session.exec(
            select(Inbox).where(
                Inbox.channel_type == CHANNEL_TYPE_INSTAGRAM,
                Inbox.channel_id == channel.id,
            )
        )
    ).first()
    if inbox is None:
        return None
    return channel, inbox


# ---------------------------------------------------------------------------
# Contact / conversation resolution
# ---------------------------------------------------------------------------
def _placeholder_name(igsid: str) -> str:
    return f"instagram-{igsid[-6:]}" if len(igsid) >= 6 else f"instagram-{igsid}"


async def _name_contact(
    session: AsyncSession,
    *,
    contact: Contact,
    channel: InstagramChannel,
    igsid: str,
) -> None:
    """Replace the placeholder with the person's name, once Meta gives it.
    A name someone already set stays."""
    if contact.name != _placeholder_name(igsid):
        return
    from app.domains.instagram.publishing_service import _graph_host_for_channel

    with graph_host(await _graph_host_for_channel(session, channel)):
        name = await fetch_contact_name(
            user_id=igsid, access_token=channel.access_token, fields="name,username"
        )
    if name:
        contact.name = name
        session.add(contact)
        await session.flush()


async def find_or_create_ig_contact(
    session: AsyncSession,
    *,
    account_id: int,
    igsid: str,
) -> Contact:
    """Find a contact by Instagram Scoped User Id via its
    ContactInbox; create one if the IGSID is new.

    Public because an outbound private reply resolves the same person the
    same way — the IGSID Meta returns for a comment reply is the one a
    later DM arrives under, so both paths must land on one contact."""
    existing = await find_contact(
        session,
        select(Contact)
        .join(ContactInbox, ContactInbox.contact_id == Contact.id)
        .where(
            Contact.account_id == account_id,
            ContactInbox.source_id == igsid,
        ),
        account_id=account_id,
        key=igsid,
    )
    if existing is not None:
        return existing

    contact = Contact(account_id=account_id, name=_placeholder_name(igsid))
    session.add(contact)
    await session.flush()
    await session.refresh(contact)
    await dispatch_contact_created(session, contact)
    return contact


async def find_or_create_ig_conversation(
    session: AsyncSession,
    *,
    contact_inbox: ContactInbox,
) -> Conversation:
    """Re-use the most recent conversation on this ContactInbox else
    mint a new one. IG threads are durable per-IGSID, same as
    Messenger threads per-PSID."""
    latest = (
        await session.exec(
            select(Conversation)
            .where(Conversation.contact_inbox_id == contact_inbox.id)
            .order_by(Conversation.id.desc())
            .limit(1)
        )
    ).first()
    if latest is not None:
        return latest
    return await create_conversation(
        session,
        contact_inbox=contact_inbox,
        params=ConversationBuilderParams(),
    )


# ---------------------------------------------------------------------------
# Read events
# ---------------------------------------------------------------------------
async def _process_read_event(
    session: AsyncSession,
    *,
    account_id: int,
    event: dict[str, Any],
) -> list[Message]:
    """Update the outbound message whose mid is in the read event.

    IG's ``read`` field carries ``mid`` (singular) plus a ``watermark``
    timestamp. We honour the explicit mid; watermark-based bulk-read
    (mark every message before T as read) lands later.
    """
    read = event.get("read")
    if not isinstance(read, dict):
        return []
    mid = read.get("mid")
    if not mid:
        return []
    msg = (
        await session.exec(
            select(Message).where(
                Message.account_id == account_id,
                Message.source_id == str(mid),
            )
        )
    ).first()
    if msg is None:
        return []
    changed = msg.status != MESSAGE_STATUS_READ
    msg.status = MESSAGE_STATUS_READ
    session.add(msg)
    await session.flush()
    if changed:
        await dispatcher.dispatch(session, MESSAGE_STATUS_CHANGED, message=msg)
    return [msg]


async def _process_unsent_event(
    session: AsyncSession, *, account_id: int, mid: str
) -> Message | None:
    """The sender took a message back (``message.is_deleted``). Its text and
    files stop being kept; the row stays so the thread keeps its order."""
    msg = (
        await session.exec(
            select(Message).where(
                Message.account_id == account_id,
                Message.source_id == mid,
            )
        )
    ).first()
    if msg is None:
        return None
    attachments = await session.exec(select(Attachment).where(Attachment.message_id == msg.id))
    for attachment in attachments.all():
        if attachment.external_url:
            await delete_stored_ig_media(attachment.external_url)
        await session.delete(attachment)
    return await soft_delete_message(session, message=msg, deleted_content=UNSENT_CONTENT)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
async def process_instagram_webhook(
    session: AsyncSession,
    *,
    payload: dict[str, Any],
) -> list[Message]:
    """Convert one IG webhook payload to Message rows.

    Returns the list of messages created or updated. Empty list is
    fine (status-only update, unknown IG account, duplicate mid,
    etc).
    """
    if str((payload or {}).get("object", "")).lower() != "instagram":
        return []
    entries = payload.get("entry") or []
    if not isinstance(entries, list):
        return []

    out: list[Message] = []

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        ig_id = str(entry.get("id") or "")
        if not ig_id:
            continue
        resolved = await _resolve_channel(session, instagram_id=ig_id)
        if resolved is None:
            continue
        channel, inbox = resolved

        for event in entry.get("messaging") or []:
            if not isinstance(event, dict):
                continue
            if "read" in event:
                out.extend(
                    await _process_read_event(
                        session,
                        account_id=channel.account_id,
                        event=event,
                    )
                )
                continue
            if "reaction" in event:
                # F21: a reaction lands on the message it names.
                from app.domains.instagram import reactions

                await reactions.apply_incoming(session, inbox=inbox, event=event)
                continue
            message_block = event.get("message")
            if not isinstance(message_block, dict):
                # F21: a tap on a button inside one of our messages.
                message_block = buttons.message_from_postback(event)
                sender_id = str((event.get("sender") or {}).get("id") or "")
                if isinstance(message_block, dict) and sender_id == ig_id:
                    # The account itself tapped a button in another
                    # business's message: its own message, like an echo.
                    message_block["is_echo"] = True
            if not isinstance(message_block, dict):
                continue
            msg = await _process_message_event(
                session,
                channel=channel,
                inbox=inbox,
                event=event,
                message_block=message_block,
            )
            if msg is not None:
                out.append(msg)

    return out


async def _we_offered(
    session: AsyncSession, conversation: Conversation, payload: str, instagram_id: str
) -> bool:
    """Whether one of our recent messages here offered that reply button,
    it is one of our ice breakers or menu options, or a flow of the account
    sent it."""
    from app.domains.flows.graph import read_payload
    from app.domains.flows.models import FlowStep
    from app.domains.instagram import profile

    if profile.is_ours(payload, instagram_id):
        return True
    flow_tap = read_payload(payload)
    if flow_tap is not None:
        step = await session.get(FlowStep, flow_tap[0])
        return step is not None and step.account_id == conversation.account_id
    rows = (
        await session.exec(
            select(Message.content_attributes)
            .where(
                Message.conversation_id == conversation.id,
                Message.message_type == MESSAGE_TYPE_OUTGOING,
            )
            .order_by(Message.id.desc())  # type: ignore[union-attr]
            .limit(50)
        )
    ).all()
    return any(buttons.offered(attrs, payload) for attrs in rows)


async def _process_message_event(
    session: AsyncSession,
    *,
    channel: InstagramChannel,
    inbox: Inbox,
    event: dict[str, Any],
    message_block: dict[str, Any],
) -> Message | None:
    """Insert (or skip-as-duplicate) one message event."""
    mid = message_block.get("mid")
    if not mid:
        return None

    if message_block.get("is_deleted"):
        return await _process_unsent_event(session, account_id=channel.account_id, mid=str(mid))

    is_echo = bool(message_block.get("is_echo"))
    # Our own send coming back: the send records it. Storing it here too
    # would race that send for the same ``source_id``.
    settings = get_settings()
    ours = filter(None, (settings.meta_app_id, settings.meta_instagram_app_id))
    if is_echo and str(message_block.get("app_id") or "") in map(str, ours):
        return None
    sender_block = event.get("sender") or {}
    recipient_block = event.get("recipient") or {}

    # Echoes: IGSID lives in ``recipient``. Inbound: in ``sender``.
    igsid = recipient_block.get("id") if is_echo else sender_block.get("id")
    igsid = str(igsid or "")
    if not igsid:
        return None

    already = (
        await session.exec(
            select(Message.id).where(
                Message.account_id == channel.account_id,
                Message.source_id == str(mid),
            )
        )
    ).first()
    if already is not None:
        log.info("instagram.inbound.skip reason=duplicate mid=%s", mid)
        return None

    body = str(message_block.get("text") or "")
    if not body and _all_ig_attachments_unsupported(message_block):
        log.info("instagram.inbound.skip reason=unsupported_attachments mid=%s", mid)
        return None

    # Resolve the media before touching the DB: an event that yields neither
    # text nor an attachment must not mint a contact/conversation either.
    attachments, content_fallback = await _build_ig_attachments(
        account_id=channel.account_id,
        message_block=message_block,
        mid=str(mid),
    )
    # F21: a reply to one of the account's stories. Meta deletes the story
    # after 24 h, so a copy is kept with the message.
    story_reply, story_attachment = await _story_reply(
        account_id=channel.account_id, message_block=message_block, mid=str(mid)
    )
    if story_attachment is not None:
        attachments = [story_attachment, *attachments]
    if not body and not content_fallback and not attachments:
        # Rails would land an empty row here; an empty bubble is worse than
        # no bubble, and the unhandled_attachment log above names the shape.
        log.info("instagram.inbound.skip reason=nothing_to_store mid=%s", mid)
        return None

    contact = await find_or_create_ig_contact(session, account_id=channel.account_id, igsid=igsid)
    await _name_contact(session, contact=contact, channel=channel, igsid=igsid)
    await enqueue_first_fetch(contact)
    contact_inbox = await ContactInboxBuilder(
        session=session,
        contact=contact,
        inbox=inbox,
        source_id=igsid,
    ).perform()
    conversation = await find_or_create_ig_conversation(session, contact_inbox=contact_inbox)
    # Ad attribution — only on genuine inbound; an echo is our own outgoing
    # message coming back and never carries a referral.
    if not is_echo and stamp_conversation(conversation, parse_messenger_referral(event)):
        session.add(conversation)
        from app.domains.crm.origin import stamp_from_referral

        await stamp_from_referral(session, conversation)

    message_type = "outgoing" if is_echo else "incoming"
    content_attributes: dict[str, Any] | None = None
    if is_echo:
        # Someone else on the account already sent it; don't send it again.
        content_attributes = {"external_echo": True}
    else:
        # F21: the contact tapped one of our quick replies.
        tapped = quick_replies.answer_from_event(message_block)
        if tapped is not None:
            content_attributes = {quick_replies.ANSWER_KEY: tapped}
        postback = message_block.get(buttons.ANSWER_KEY)
        if isinstance(postback, dict):
            content_attributes = {buttons.ANSWER_KEY: postback}
            if not await _we_offered(
                session,
                conversation,
                str(postback.get("payload") or ""),
                str(channel.instagram_id),
            ):
                # Not a button of ours: the account itself tapped one in
                # another business's message, and Meta tells it too, with
                # the same shape as a customer's tap. Its own message.
                message_type = "outgoing"
                content_attributes = {"external_echo": True}
    if story_reply is not None:
        content_attributes = {**(content_attributes or {}), STORY_REPLY_KEY: story_reply}

    try:
        # A savepoint, so losing the race below rolls back only this insert
        # — one payload can carry several events and the rest are fine.
        async with session.begin_nested():
            msg = await create_message(
                session,
                conversation=conversation,
                params=_MessageBuilderParams(
                    content=body or content_fallback,
                    message_type=message_type,
                    source_id=str(mid),
                    attachments=attachments or None,
                    content_attributes=content_attributes,
                ),
                user_id=None,
            )
    except IntegrityError:
        # The duplicate check above passed and the row still collided, so
        # the other writer committed in between — most often the worker
        # recording the very send this is an echo of. Not an error: the
        # message is stored, just not by us.
        log.info("instagram.inbound.skip reason=duplicate_race mid=%s", mid)
        return None
    except Exception:
        log.exception("instagram.inbound.create_message_failed mid=%s", mid)
        return None
    return msg


__all__ = [
    "find_or_create_ig_contact",
    "find_or_create_ig_conversation",
    "process_instagram_webhook",
]
