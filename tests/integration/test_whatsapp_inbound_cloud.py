"""Integration tests for the WhatsApp Cloud webhook processor.

Walks Meta webhook payloads through :func:`process_cloud_webhook`
and asserts the right Contact + ContactInbox + Conversation +
Message rows land. The shared :func:`create_message` cascade fires
the same post-create hooks as agent-side flows (last_activity_at
bump, MESSAGE_CREATED dispatch).

Anchors:
  reference/chatwoot/app/services/whatsapp/incoming_message_whatsapp_cloud_service.rb
  reference/chatwoot/app/services/whatsapp/incoming_message_base_service.rb
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlmodel import select

from app.core.storage import object_url
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations import events as ev
from app.domains.conversations import listeners as listeners_mod
from app.domains.conversations.listeners import wait_for_pending_broadcasts
from app.domains.conversations.models import (
    FILE_TYPE_CONTACT,
    FILE_TYPE_FILE,
    MESSAGE_STATUS_FAILED,
    MESSAGE_STATUS_READ,
    MESSAGE_TYPE_INCOMING,
    Attachment,
    Conversation,
    Message,
)
from app.domains.inboxes.models import (
    WHATSAPP_PROVIDER_CLOUD,
    Inbox,
    WhatsappChannel,
)
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams

# Resolve mappers (Conversation.team forward-ref) before first DB op.
from app.domains.teams import models as _teams  # noqa: F401
from app.domains.whatsapp.incoming_cloud import process_cloud_webhook

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------
async def _seed_inbox(
    db_session, *, phone_number: str = "+15558881212", suffix: str = ""
) -> tuple[WhatsappChannel, Inbox]:
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@wac.example.com",
            account_name=f"WAC{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="WA Inbox",
            channel_type="whatsapp",
            channel_params={
                "phone_number": phone_number,
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "EAAxxxx",
                    "phone_number_id": "p1",
                    "business_account_id": "b1",
                },
            },
        ),
    ).perform()
    assert isinstance(result.channel, WhatsappChannel)
    return result.channel, result.inbox


def _text_message_payload(
    *,
    from_phone: str,
    wamid: str,
    body: str,
    profile_name: str | None = None,
    timestamp: str = "1700000000",
) -> dict[str, Any]:
    """Build a Cloud-shaped webhook with one text message."""
    contacts: list[dict[str, Any]] = []
    if profile_name:
        contacts.append({
            "profile": {"name": profile_name},
            "wa_id": from_phone,
        })
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "biz-id",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"display_phone_number": "+15551112233"},
                            "contacts": contacts,
                            "messages": [
                                {
                                    "from": from_phone,
                                    "id": wamid,
                                    "timestamp": timestamp,
                                    "type": "text",
                                    "text": {"body": body},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def _status_payload(
    *, wamid: str, status: str, errors: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": wamid,
        "status": status,
        "timestamp": "1700000000",
        "recipient_id": "5557654321",
    }
    if errors:
        body["errors"] = errors
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "biz-id",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"display_phone_number": "+15551112233"},
                            "statuses": [body],
                        },
                    }
                ],
            }
        ],
    }


# ---------------------------------------------------------------------------
# Text-message ingest
# ---------------------------------------------------------------------------
async def test_text_message_creates_contact_conversation_and_message(
    db_session,
):
    channel, inbox = await _seed_inbox(db_session, suffix="-text")
    payload = _text_message_payload(
        from_phone="5551234567",
        wamid="wamid.aaa",
        body="hi there",
        profile_name="Diana",
    )
    out = await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=payload
    )
    assert len(out) == 1
    msg = out[0]
    assert msg.message_type == MESSAGE_TYPE_INCOMING
    assert msg.content == "hi there"
    assert msg.source_id == "wamid.aaa"

    contact = (
        await db_session.exec(
            select(Contact).where(Contact.phone_number == "+5551234567")
        )
    ).first()
    assert contact is not None
    assert contact.name == "Diana"

    # ContactInbox keyed by phone.
    ci = (
        await db_session.exec(
            select(ContactInbox).where(
                ContactInbox.contact_id == contact.id,
                ContactInbox.inbox_id == inbox.id,
            )
        )
    ).first()
    assert ci is not None
    assert ci.source_id == "+5551234567"


async def test_duplicate_wamid_is_idempotent(db_session):
    channel, inbox = await _seed_inbox(db_session, suffix="-dup")
    payload = _text_message_payload(
        from_phone="5552223344", wamid="wamid.dup", body="once"
    )
    first = await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=payload
    )
    second = await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=payload
    )
    assert len(first) == 1
    assert second == []
    rows = list(
        (
            await db_session.exec(
                select(Message).where(Message.source_id == "wamid.dup")
            )
        ).all()
    )
    assert len(rows) == 1


async def test_parallel_redelivery_of_a_wamid_is_skipped_quietly(
    db_session, monkeypatch
):
    """Meta delivered one message twice at once: both requests passed the
    duplicate check before either inserted. The loser used to poison the
    session and the webhook answered 500 on commit."""
    from app.domains.whatsapp import incoming_cloud

    channel, inbox = await _seed_inbox(db_session, suffix="-race")
    payload = _text_message_payload(
        from_phone="5554445566", wamid="wamid.race", body="twice"
    )
    real_build = incoming_cloud._build_media_attachments
    raced = False

    async def _other_delivery_lands_first(**kwargs):
        # Runs after this delivery's duplicate check and before its insert,
        # the window the parallel request committed in.
        nonlocal raced
        if not raced:
            raced = True
            await process_cloud_webhook(
                db_session, channel=channel, inbox=inbox, payload=payload
            )
        return await real_build(**kwargs)

    monkeypatch.setattr(
        incoming_cloud, "_build_media_attachments", _other_delivery_lands_first
    )
    out = await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=payload
    )
    assert out == []
    # The session is still usable, so the request can commit.
    rows = list(
        (
            await db_session.exec(
                select(Message).where(Message.source_id == "wamid.race")
            )
        ).all()
    )
    assert len(rows) == 1


async def test_unprocessable_message_types_are_dropped(db_session):
    channel, inbox = await _seed_inbox(db_session, suffix="-dropped")
    # Ephemeral / request_welcome types: Chatwoot drops these at the front
    # of the processor.
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "biz",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messages": [
                                {
                                    "from": "5553334455",
                                    "id": "wamid.ephemeral",
                                    "type": "ephemeral",
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    out = await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=payload
    )
    assert out == []


async def _attachments(db_session, message: Message) -> list[Attachment]:
    return list(
        (
            await db_session.exec(
                select(Attachment)
                .where(Attachment.message_id == message.id)
                .order_by(Attachment.id)
            )
        ).all()
    )


def _messages_payload(*messages: dict[str, Any]) -> dict[str, Any]:
    """A Cloud-shaped webhook carrying these messages as they are."""
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "biz-id",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"display_phone_number": "+15551112233"},
                            "messages": list(messages),
                        },
                    }
                ],
            }
        ],
    }


async def test_a_reaction_an_edit_and_a_deletion_land_on_their_message(db_session):
    """The customer reacts to, edits and deletes what they sent: the message
    changes, no new one is stored (the AI would answer it)."""
    channel, inbox = await _seed_inbox(db_session, suffix="-changes")
    customer = "5556667788"
    first = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_text_message_payload(
            from_phone=customer, wamid="wamid.orig", body="Quiero un turno"
        ),
    )
    message = first[0]
    out = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_messages_payload(
            {
                "from": customer,
                "id": "wamid.react1",
                "type": "reaction",
                "reaction": {"message_id": "wamid.orig", "emoji": "👍"},
            },
            {
                "from": customer,
                "id": "wamid.edit1",
                "type": "edit",
                "edit": {
                    "original_message_id": "wamid.orig",
                    "message": {"type": "text", "text": {"body": "Quiero dos turnos"}},
                },
            },
        ),
    )
    assert [m.id for m in out] == [message.id, message.id]
    await db_session.refresh(message)
    assert message.content == "Quiero dos turnos"
    assert message.content_attributes["edited"] is True
    assert message.content_attributes["reactions"] == {"contact": "👍"}

    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_messages_payload(
            {
                "from": customer,
                "id": "wamid.revoke1",
                "type": "revoke",
                "revoke": {"original_message_id": "wamid.orig"},
            },
        ),
    )
    await db_session.refresh(message)
    assert message.content_attributes["deleted"] is True
    assert not message.content

    # An edit that comes late doesn't bring the deleted text back.
    late = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_messages_payload(
            {
                "from": customer,
                "id": "wamid.edit2",
                "type": "edit",
                "edit": {
                    "original_message_id": "wamid.orig",
                    "message": {"type": "text", "text": {"body": "Quiero tres turnos"}},
                },
            },
        ),
    )
    assert late == []
    await db_session.refresh(message)
    assert not message.content
    rows = (
        await db_session.exec(
            select(Message).where(Message.conversation_id == message.conversation_id)
        )
    ).all()
    assert [m.id for m in rows] == [message.id]


async def test_the_panel_is_told_and_a_deleted_photo_takes_its_file(
    db_session, monkeypatch
):
    """Through the listeners, as the webhook runs them: a reaction and a
    deletion go out as ``message.updated``, and the deleted photo's file
    stops being kept."""
    sent: list[tuple[str, dict[str, Any]]] = []

    class _Recorder:
        async def publish(self, channels: list[str], event: str, data: dict[str, Any]) -> int:
            sent.append((event, data))
            return len(channels)

    async def _broadcaster() -> _Recorder:
        return _Recorder()

    removed: list[str] = []

    async def _delete_object(key: str) -> None:
        removed.append(key)

    async def _stored(channel, *, account_id, media_id):
        return {
            "external_url": object_url(f"accounts/{account_id}/whatsapp/{media_id}.jpg"),
            "extension": "jpg",
        }

    monkeypatch.setattr(listeners_mod, "get_broadcaster", _broadcaster)
    monkeypatch.setattr("app.domains.whatsapp.media.delete_object", _delete_object)
    monkeypatch.setattr("app.domains.whatsapp.incoming_cloud.download_and_store_media", _stored)
    channel, inbox = await _seed_inbox(db_session, suffix="-told")
    customer = "5554443322"
    photo = (
        await process_cloud_webhook(
            db_session,
            channel=channel,
            inbox=inbox,
            payload=_messages_payload(
                {"from": customer, "id": "wamid.photo", "type": "image", "image": {"id": "img-1"}},
            ),
        )
    )[0]
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_messages_payload(
            {
                "from": customer,
                "id": "wamid.heart",
                "type": "reaction",
                "reaction": {"message_id": "wamid.photo", "emoji": "❤️"},
            },
            {
                "from": customer,
                "id": "wamid.gone",
                "type": "revoke",
                "revoke": {"original_message_id": "wamid.photo"},
            },
        ),
    )
    await db_session.commit()
    await wait_for_pending_broadcasts()

    updates = [data for event, data in sent if event == ev.MESSAGE_UPDATED]
    assert [u["id"] for u in updates] == [photo.id, photo.id]
    assert updates[0]["content_attributes"]["reactions"] == {"contact": "❤️"}
    assert updates[1]["content_attributes"]["deleted"] is True
    assert not updates[1].get("attachments")
    assert await _attachments(db_session, photo) == []
    assert removed == [f"accounts/{channel.account_id}/whatsapp/img-1.jpg"]


async def test_a_shared_contact_and_a_document_keep_their_names(db_session, monkeypatch):
    async def _stored(channel, *, account_id, media_id):
        return {"external_url": "whatsapp/doc-1.pdf", "extension": "pdf"}

    monkeypatch.setattr("app.domains.whatsapp.incoming_cloud.download_and_store_media", _stored)
    channel, inbox = await _seed_inbox(db_session, suffix="-cards")
    out = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_messages_payload(
            {
                "from": "5557778899",
                "id": "wamid.card",
                "type": "contacts",
                "contacts": [
                    {
                        "name": {
                            "formatted_name": "Ana Pérez",
                            "first_name": "Ana",
                            "last_name": "Pérez",
                        },
                        "phones": [
                            {"phone": "+598 99 111 333", "type": "CELL"},
                            {"phone": "+598 4733 0000", "type": "WORK"},
                        ],
                    },
                    {"name": {"formatted_name": "Sin teléfono"}},
                ],
            },
            {
                "from": "5557778899",
                "id": "wamid.doc",
                "type": "document",
                "document": {"id": "doc-1", "filename": "inscripción.pdf"},
            },
        ),
    )
    card, doc = out
    assert card.content == "Ana Pérez, Sin teléfono"
    assert [(a.file_type, a.fallback_title, a.meta) for a in await _attachments(db_session, card)] == [
        (FILE_TYPE_CONTACT, "+598 99 111 333", {"firstName": "Ana", "lastName": "Pérez", "name": "Ana Pérez"}),
        (FILE_TYPE_CONTACT, "+598 4733 0000", {"firstName": "Ana", "lastName": "Pérez", "name": "Ana Pérez"}),
        (FILE_TYPE_CONTACT, None, {"name": "Sin teléfono"}),
    ]
    assert doc.content is None
    assert [(a.file_type, a.fallback_title, a.extension) for a in await _attachments(db_session, doc)] == [
        (FILE_TYPE_FILE, "inscripción.pdf", "pdf")
    ]


async def test_a_message_with_nothing_to_show_says_so(db_session):
    """A Flows reply used to land as an empty bubble, and a poll or a
    view-once photo (Meta's ``unsupported``) not at all: now a note says
    something came."""
    channel, inbox = await _seed_inbox(db_session, suffix="-unsupported")
    out = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_messages_payload(
            {
                "from": "5558889900",
                "id": "wamid.flow",
                "type": "interactive",
                "interactive": {"type": "nfm_reply", "nfm_reply": {"response_json": "{}"}},
            },
            {
                "from": "5558889900",
                "id": "wamid.poll",
                "type": "unsupported",
                "errors": [{"code": 131051, "title": "Message type unknown"}],
            },
        ),
    )
    assert len(out) == 2
    assert [m.content for m in out] == [None, None]
    assert [m.content_attributes for m in out] == [{"is_unsupported": True}] * 2


async def test_button_reply_uses_button_title(db_session):
    """``button`` payload — Meta's interactive-button replies. Body
    text should be the button title."""
    channel, inbox = await _seed_inbox(db_session, suffix="-button")
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "biz",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messages": [
                                {
                                    "from": "5554445566",
                                    "id": "wamid.btn",
                                    "type": "interactive",
                                    "interactive": {
                                        "type": "button_reply",
                                        "button_reply": {
                                            "id": "btn-1",
                                            "title": "Yes please",
                                        },
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    out = await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload=payload
    )
    assert len(out) == 1
    assert out[0].content == "Yes please"


async def test_two_messages_from_same_sender_share_conversation(db_session):
    """A second incoming from a familiar phone reuses the existing
    Conversation rather than minting a new one."""
    channel, inbox = await _seed_inbox(db_session, suffix="-share")
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_text_message_payload(
            from_phone="5557778899", wamid="wamid.s1", body="hello"
        ),
    )
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_text_message_payload(
            from_phone="5557778899", wamid="wamid.s2", body="anybody?"
        ),
    )
    convs = list(
        (await db_session.exec(select(Conversation))).all()
    )
    assert len(convs) == 1


# ---------------------------------------------------------------------------
# Status events
# ---------------------------------------------------------------------------
async def test_status_event_updates_message_status(db_session):
    """Send a message via the inbound path (which assigns a WAMID via
    ``source_id``) then deliver a ``status: read`` event to update it."""
    channel, inbox = await _seed_inbox(db_session, suffix="-status")
    # Seed: simulate an outbound message we sent that Meta echoed
    # back. Easiest: insert a Message row directly with a known WAMID.
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_text_message_payload(
            from_phone="5550000111", wamid="wamid.outbound", body="hi"
        ),
    )

    out = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_status_payload(wamid="wamid.outbound", status="read"),
    )
    assert len(out) == 1
    msg = out[0]
    assert msg.status == MESSAGE_STATUS_READ


async def test_status_failed_stashes_error(db_session):
    channel, inbox = await _seed_inbox(db_session, suffix="-fail")
    await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_text_message_payload(
            from_phone="5550000222", wamid="wamid.fail", body="hi"
        ),
    )
    out = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_status_payload(
            wamid="wamid.fail",
            status="failed",
            errors=[{"code": 131_014, "title": "(#131014) Message Failed"}],
        ),
    )
    assert len(out) == 1
    msg = out[0]
    assert msg.status == MESSAGE_STATUS_FAILED
    err = (msg.content_attributes or {}).get("external_error", "")
    assert "131014" in err


async def test_status_event_for_unknown_message_is_noop(db_session):
    channel, inbox = await _seed_inbox(db_session, suffix="-unknown")
    out = await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload=_status_payload(wamid="wamid.never-seen", status="sent"),
    )
    assert out == []


# ---------------------------------------------------------------------------
# Malformed payloads
# ---------------------------------------------------------------------------
async def test_empty_payload_returns_empty(db_session):
    channel, inbox = await _seed_inbox(db_session, suffix="-empty")
    assert await process_cloud_webhook(
        db_session, channel=channel, inbox=inbox, payload={}
    ) == []
    assert await process_cloud_webhook(
        db_session,
        channel=channel,
        inbox=inbox,
        payload={"entry": []},
    ) == []
