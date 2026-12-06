# ruff: noqa: F811  (pytest fixtures imported from the onboarding tests)
"""WhatsApp coexistence (F2): a WhatsApp Business app number connected by
Embedded Signup keeps working on the phone.

* The popup names only the WABA: the number is the one on the app, it is
  not registered again, and its contacts and history are requested.
* ``smb_message_echoes``: what the business answers from the phone shows
  in the conversation and is never sent again.
* ``history``: old chats land quietly (resolved, original dates).
* ``smb_app_state_sync``: the phone's contacts.
* ``account_update``: a disconnected number is marked, and unmarked when
  it reconnects.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
import respx
from sqlmodel import select

from app.domains.contacts.models import Contact
from app.domains.conversations import events as ev
from app.domains.conversations import listeners as listeners_mod
from app.domains.conversations.listeners import wait_for_pending_broadcasts
from app.domains.conversations.models import (
    CONVERSATION_STATUS_RESOLVED,
    MESSAGE_STATUS_READ,
    MESSAGE_TYPE_INCOMING,
    MESSAGE_TYPE_OUTGOING,
    Attachment,
    Conversation,
    Message,
    file_type_to_str,
)
from app.domains.inboxes.models import Inbox, WhatsappChannel
from tests.integration.test_multitenant_onboarding import (  # noqa: F401  (fixtures)
    GRAPH,
    _account,
    _channel_for,
    _meta,
    _whatsapp_inbox,
    client,
    multitenant,
)

pytestmark = pytest.mark.integration


def _coexistence_meta(mock: respx.MockRouter) -> dict[str, respx.Route]:
    routes = _meta(mock)
    routes["phones"] = mock.get(f"{GRAPH}/waba-1/phone_numbers").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "pn-1",
                        "display_phone_number": "+598 92 111 222",
                        "verified_name": "Tienda Uno",
                        "code_verification_status": "NOT_VERIFIED",
                        "platform_type": "CLOUD_API",
                        "is_on_biz_app": True,
                    }
                ]
            },
        )
    )
    routes["app_data"] = mock.post(f"{GRAPH}/pn-1/smb_app_data").mock(
        return_value=httpx.Response(
            200, json={"messaging_product": "whatsapp", "request_id": "req-1"}
        )
    )
    return routes


async def test_a_business_app_number_connects_and_asks_for_its_data(client, db_session):
    a, headers = await _account(db_session, "-coex")
    with respx.mock(assert_all_called=False) as mock:
        routes = _coexistence_meta(mock)
        resp = await client.post(
            f"/api/v1/accounts/{a.account.id}/whatsapp/embedded_signup",
            headers=headers,
            json={"code": "code-1", "waba_id": "waba-1"},
        )
    assert resp.status_code == 200, resp.text

    channel = await _channel_for(db_session, "+59892111222")
    assert channel is not None
    config = channel.provider_config
    assert config["phone_number_id"] == "pn-1"
    assert config["coexistence"] is True
    assert config["coexistence_sync"]["contacts"] == "requested"
    assert config["coexistence_sync"]["history"] == "requested"
    # Already registered on the app: no registration, even if Meta says
    # the code is not verified.
    assert not routes["register"].called
    kinds = [json.loads(c.request.content)["sync_type"] for c in routes["app_data"].calls]
    assert kinds == ["smb_app_state_sync", "history"]


async def test_a_failed_sync_request_still_connects_the_number(client, db_session):
    a, headers = await _account(db_session, "-coex-fail")
    with respx.mock(assert_all_called=False) as mock:
        routes = _coexistence_meta(mock)
        routes["app_data"].mock(return_value=httpx.Response(500, json={}))
        resp = await client.post(
            f"/api/v1/accounts/{a.account.id}/whatsapp/embedded_signup",
            headers=headers,
            json={"code": "code-1", "waba_id": "waba-1"},
        )
    assert resp.status_code == 200, resp.text
    channel = await _channel_for(db_session, "+59892111222")
    assert channel is not None
    assert channel.provider_config["coexistence_sync"]["history"] == "failed"


async def test_without_a_number_a_waba_with_several_is_refused(client, db_session):
    a, headers = await _account(db_session, "-coex-many")
    with respx.mock(assert_all_called=False) as mock:
        routes = _meta(mock)
        routes["phones"].mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "pn-1", "display_phone_number": "+598 92 111 222"},
                        {"id": "pn-2", "display_phone_number": "+598 92 333 444"},
                    ]
                },
            )
        )
        resp = await client.post(
            f"/api/v1/accounts/{a.account.id}/whatsapp/embedded_signup",
            headers=headers,
            json={"code": "code-1", "waba_id": "waba-1"},
        )
    assert resp.status_code == 422
    assert await _channel_for(db_session, "+59892111222") is None


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------
BUSINESS = "59891000009"


async def _coexistence_inbox(
    db_session, suffix: str, headers: dict | None = None
) -> tuple[Any, Inbox]:
    owner, new_headers = await _account(db_session, suffix)
    if headers is not None:
        headers.update(new_headers)
    inbox = await _whatsapp_inbox(db_session, owner, phone=f"+{BUSINESS}", number_id="pn-c")
    channel = await db_session.get(WhatsappChannel, inbox.channel_id)
    channel.provider_config = {**channel.provider_config, "coexistence": True}
    db_session.add(channel)
    await db_session.flush()
    return owner, inbox


async def _post(client, field: str, value: dict[str, Any], *, entry_id: str = "waba-x") -> None:
    payload = {
        "object": "whatsapp_business_account",
        "entry": [{"id": entry_id, "changes": [{"field": field, "value": value}]}],
    }
    resp = await client.post("/webhooks/whatsapp", content=json.dumps(payload))
    assert resp.status_code == 200


def _metadata() -> dict[str, str]:
    return {"display_phone_number": BUSINESS, "phone_number_id": "pn-c"}


async def _messages(db_session, inbox: Inbox) -> list[Message]:
    return list(
        (
            await db_session.exec(
                select(Message).where(Message.inbox_id == inbox.id).order_by(Message.created_at)
            )
        ).all()
    )


async def test_a_reply_from_the_phone_shows_in_the_conversation(client, db_session, monkeypatch):
    sent: list[int] = []

    async def _no_send(session, *, message, conversation):
        sent.append(message.id)

    monkeypatch.setattr("app.domains.conversations.service._maybe_send_outbound_whatsapp", _no_send)
    _, inbox = await _coexistence_inbox(db_session, "-coex-echo")
    await _post(
        client,
        "smb_message_echoes",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "message_echoes": [
                {
                    "from": BUSINESS,
                    "to": "59899111222",
                    "id": "wamid.echo1",
                    "timestamp": "1739230955",
                    "type": "text",
                    "text": {"body": "Te lo mando hoy"},
                }
            ],
        },
    )
    rows = await _messages(db_session, inbox)
    assert [(m.content, m.message_type) for m in rows] == [
        ("Te lo mando hoy", MESSAGE_TYPE_OUTGOING)
    ]
    assert rows[0].content_attributes.get("external_echo") is True
    assert sent == []
    # Delivered twice by Meta: kept once.
    await _post(
        client,
        "smb_message_echoes",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "message_echoes": [
                {
                    "from": BUSINESS,
                    "to": "59899111222",
                    "id": "wamid.echo1",
                    "type": "text",
                    "text": {"body": "Te lo mando hoy"},
                }
            ],
        },
    )
    assert len(await _messages(db_session, inbox)) == 1


async def _attachments(db_session, message: Message) -> list[Attachment]:
    return list(
        (await db_session.exec(select(Attachment).where(Attachment.message_id == message.id))).all()
    )


async def _echoes(client, *echoes: dict[str, Any]) -> None:
    await _post(
        client,
        "smb_message_echoes",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "message_echoes": [{"from": BUSINESS, "to": "59899111222", **e} for e in echoes],
        },
    )


@pytest.fixture
def _phone_media(monkeypatch):
    """No send to Meta, and media ``media-1`` / ``doc-1`` download; any
    other id fails."""

    async def _no_send(session, *, message, conversation):
        return None

    async def _stored(channel, *, account_id, media_id):
        files = {"media-1": ("foto", "jpg"), "doc-1": ("doc", "pdf")}
        if media_id not in files:
            return None
        name, ext = files[media_id]
        return {"external_url": f"whatsapp/{name}.{ext}", "extension": ext}

    monkeypatch.setattr("app.domains.conversations.service._maybe_send_outbound_whatsapp", _no_send)
    monkeypatch.setattr("app.domains.whatsapp.incoming_cloud.download_and_store_media", _stored)


async def test_media_and_cards_from_the_phone_show_with_their_files(
    client, db_session, _phone_media
):
    _, inbox = await _coexistence_inbox(db_session, "-coex-photo")
    await _echoes(
        client,
        {"id": "wamid.photo1", "type": "image", "image": {"id": "media-1"}},
        {
            "id": "wamid.doc1",
            "type": "document",
            "document": {"id": "doc-1", "filename": "presupuesto.pdf", "caption": "El presupuesto"},
        },
        {
            "id": "wamid.card1",
            "type": "contacts",
            "contacts": [
                {
                    "name": {"formatted_name": "Ana Pérez", "first_name": "Ana"},
                    "phones": [{"phone": "+598 99 111 333", "type": "CELL"}],
                }
            ],
        },
        # A download that fails, and a kind of message with nothing to show:
        # a note instead of an empty bubble or a "[image]" text.
        {"id": "wamid.photo2", "type": "image", "image": {"id": "media-2"}},
        {"id": "wamid.poll1", "type": "poll", "poll": {"options": []}},
    )
    # One webhook, one transaction: ``created_at`` can tie, the id can't.
    rows = sorted(await _messages(db_session, inbox), key=lambda m: m.id)
    photo, doc, card, failed, poll = rows
    assert [(file_type_to_str(a.file_type), a.external_url) for a in await _attachments(db_session, photo)] == [
        ("image", "whatsapp/foto.jpg")
    ]
    assert doc.content == "El presupuesto"
    assert [(a.fallback_title, a.extension) for a in await _attachments(db_session, doc)] == [
        ("presupuesto.pdf", "pdf")
    ]
    assert card.content == "Ana Pérez"
    assert [
        (file_type_to_str(a.file_type), a.fallback_title, a.meta)
        for a in await _attachments(db_session, card)
    ] == [("contact", "+598 99 111 333", {"firstName": "Ana", "name": "Ana Pérez"})]
    for message in (failed, poll):
        assert message.content is None
        assert message.content_attributes["is_unsupported"] is True
        assert await _attachments(db_session, message) == []
    assert all(m.content_attributes["external_echo"] is True for m in rows)


async def test_reactions_edits_and_deletions_from_the_phone_touch_the_message(
    client, db_session, _phone_media
):
    _, inbox = await _coexistence_inbox(db_session, "-coex-change")
    await _echoes(
        client,
        {"id": "wamid.orig", "type": "text", "text": {"body": "Mañana a las 10"}},
        {"id": "wamid.gone", "type": "text", "text": {"body": "Te mandé otra cosa"}},
    )
    original, gone = sorted(await _messages(db_session, inbox), key=lambda m: m.id)
    await _echoes(
        client,
        {"id": "wamid.r1", "type": "reaction", "reaction": {"message_id": "wamid.orig", "emoji": "❤️"}},
        {
            "id": "wamid.e1",
            "type": "edit",
            "edit": {
                "original_message_id": "wamid.orig",
                "message": {"type": "text", "text": {"body": "Mañana a las 11"}},
            },
        },
        {"id": "wamid.v1", "type": "revoke", "revoke": {"original_message_id": "wamid.gone"}},
        # About a message that isn't here: nothing to touch, nothing stored.
        {"id": "wamid.r2", "type": "reaction", "reaction": {"message_id": "wamid.x", "emoji": "👍"}},
    )
    assert sorted(m.id for m in await _messages(db_session, inbox)) == [original.id, gone.id]
    await db_session.refresh(original)
    await db_session.refresh(gone)
    assert original.content == "Mañana a las 11"
    assert original.content_attributes["edited"] is True
    assert original.content_attributes["reactions"] == {"business": "❤️"}
    assert gone.content_attributes["deleted"] is True
    assert not gone.content
    # The reaction taken back.
    await _echoes(
        client,
        {"id": "wamid.r3", "type": "reaction", "reaction": {"message_id": "wamid.orig", "emoji": ""}},
    )
    await db_session.refresh(original)
    assert original.content_attributes["reactions"] == {}
    # Only who sent a message edits or deletes it: not the customer.
    await _post(
        client,
        "messages",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "messages": [
                {
                    "from": "59899111222",
                    "id": "wamid.v2",
                    "type": "revoke",
                    "revoke": {"original_message_id": "wamid.orig"},
                }
            ],
        },
    )
    await db_session.refresh(original)
    assert original.content == "Mañana a las 11"
    assert "deleted" not in original.content_attributes


async def test_history_lands_quietly_with_its_dates(client, db_session):
    _, inbox = await _coexistence_inbox(db_session, "-coex-hist")
    await _post(
        client,
        "history",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "history": [
                {
                    "metadata": {"phase": 1, "chunk_order": 1, "progress": 100},
                    "threads": [
                        {
                            "id": "59899333444",
                            "messages": [
                                {
                                    "from": BUSINESS,
                                    "id": "wamid.h1",
                                    "timestamp": "1739230955",
                                    "type": "text",
                                    "text": {"body": "Hola, ¿en qué te ayudo?"},
                                    "history_context": {"status": "read"},
                                },
                                {
                                    "from": BUSINESS,
                                    "id": "wamid.h2",
                                    "timestamp": "1739230960",
                                    "type": "media_placeholder",
                                    "history_context": {"status": "read"},
                                },
                                {
                                    "from": "59899333444",
                                    "id": "wamid.h3",
                                    "timestamp": "1739230970",
                                    "type": "text",
                                    "text": {"body": "¿Tienen turnos?"},
                                    "history_context": {"status": "read"},
                                },
                            ],
                        }
                    ],
                }
            ],
        },
    )
    rows = await _messages(db_session, inbox)
    assert [(m.content, m.message_type) for m in rows] == [
        ("Hola, ¿en qué te ayudo?", MESSAGE_TYPE_OUTGOING),
        ("¿Tienen turnos?", MESSAGE_TYPE_INCOMING),
    ]
    assert rows[0].created_at.timestamp() == 1739230955
    # The delivery state Meta reported comes along.
    assert rows[0].status == MESSAGE_STATUS_READ
    conversation = await db_session.get(Conversation, rows[0].conversation_id)
    assert conversation.status == CONVERSATION_STATUS_RESOLVED
    channel = await db_session.get(WhatsappChannel, inbox.channel_id)
    assert channel.provider_config["coexistence_sync"]["history"] == "done"


async def test_history_edits_land_on_their_message_and_errors_show_a_note(
    client, db_session, monkeypatch
):
    sent: list[str] = []

    class _Recorder:
        async def publish(self, channels: list[str], event: str, data: dict[str, Any]) -> int:
            sent.append(event)
            return len(channels)

    async def _broadcaster() -> _Recorder:
        return _Recorder()

    monkeypatch.setattr(listeners_mod, "get_broadcaster", _broadcaster)
    _, inbox = await _coexistence_inbox(db_session, "-coex-hist-edit")
    customer = "59899555666"
    await _post(
        client,
        "history",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "history": [
                {
                    "metadata": {"phase": 1, "chunk_order": 1, "progress": 100},
                    "threads": [
                        {
                            "id": customer,
                            "messages": [
                                {
                                    "from": customer,
                                    "id": "wamid.he1",
                                    "timestamp": "1739230955",
                                    "type": "text",
                                    "text": {"body": "¿Tienen lugar el lunes?"},
                                },
                                {
                                    "from": customer,
                                    "id": "wamid.he2",
                                    "timestamp": "1739230960",
                                    "type": "edit",
                                    "edit": {
                                        "original_message_id": "wamid.he1",
                                        "message": {
                                            "type": "text",
                                            "text": {"body": "¿Tienen lugar el martes?"},
                                        },
                                    },
                                },
                                {
                                    "from": customer,
                                    "id": "wamid.he3",
                                    "timestamp": "1739230970",
                                    "type": "errors",
                                    "errors": [{"code": 131051, "title": "Unsupported"}],
                                },
                            ],
                        }
                    ],
                }
            ],
        },
    )
    rows = await _messages(db_session, inbox)
    assert [
        (m.content, m.content_attributes.get("edited"), m.content_attributes.get("is_unsupported"))
        for m in rows
    ] == [("¿Tienen lugar el martes?", True, None), (None, None, True)]
    # Quiet, like the rest of the import.
    await wait_for_pending_broadcasts()
    assert ev.MESSAGE_UPDATED not in sent


async def test_declined_history_is_noted(client, db_session):
    _, inbox = await _coexistence_inbox(db_session, "-coex-decl")
    await _post(
        client,
        "history",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "history": [{"errors": [{"code": 2593109, "title": "History sync is turned off"}]}],
        },
    )
    channel = await db_session.get(WhatsappChannel, inbox.channel_id)
    assert channel.provider_config["coexistence_sync"]["history"] == "declined"
    assert await _messages(db_session, inbox) == []


async def test_the_phone_contacts_become_contacts(client, db_session):
    owner, _ = await _coexistence_inbox(db_session, "-coex-contacts")
    await _post(
        client,
        "smb_app_state_sync",
        {
            "messaging_product": "whatsapp",
            "metadata": _metadata(),
            "state_sync": [
                {
                    "type": "contact",
                    "contact": {
                        "full_name": "Pablo Morales",
                        "first_name": "Pablo",
                        "phone_number": "59899555666",
                    },
                    "action": "add",
                    "metadata": {"timestamp": "1738346006"},
                },
                {
                    "type": "contact",
                    "contact": {"phone_number": "59899777888"},
                    "action": "remove",
                    "metadata": {"timestamp": "1738346006"},
                },
            ],
        },
    )
    contacts = (
        await db_session.exec(select(Contact).where(Contact.account_id == owner.account.id))
    ).all()
    assert {(c.phone_number, c.name) for c in contacts} == {("+59899555666", "Pablo Morales")}


async def test_a_disconnected_number_is_marked_until_it_reconnects(client, db_session):
    _, inbox = await _coexistence_inbox(db_session, "-coex-off")
    await _post(
        client,
        "account_update",
        {
            "event": "PARTNER_REMOVED",
            "waba_info": {"waba_id": "waba-x", "owner_business_id": "biz-1"},
            "disconnection_info": {"reason": "PRIMARY_INACTIVITY", "initiated_by": "SYSTEM"},
        },
        entry_id="partner-1",
    )
    channel = await db_session.get(WhatsappChannel, inbox.channel_id)
    await db_session.refresh(channel)
    off = channel.provider_config["coexistence_disconnected"]
    assert off["reason"] == "PRIMARY_INACTIVITY" and off["initiated_by"] == "SYSTEM"

    await _post(client, "account_update", {"event": "ACCOUNT_RECONNECTED"}, entry_id="waba-x")
    await db_session.refresh(channel)
    assert "coexistence_disconnected" not in channel.provider_config


async def test_the_inbox_shows_the_import_and_the_disconnection(client, db_session):
    headers: dict = {}
    owner, inbox = await _coexistence_inbox(db_session, "-coex-show", headers)
    channel = await db_session.get(WhatsappChannel, inbox.channel_id)
    channel.provider_config = {
        **channel.provider_config,
        "coexistence_sync": {
            "contacts": "done",
            "history": "importing",
            "progress": 40,
            "history_request_id": "req-secret",
        },
        "coexistence_disconnected": {
            "event": "PARTNER_REMOVED",
            "reason": "PRIMARY_INACTIVITY",
            "initiated_by": "SYSTEM",
            "at": "2026-11-25T10:00:00+00:00",
        },
    }
    db_session.add(channel)
    await db_session.flush()

    resp = await client.get(
        f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}", headers=headers
    )
    assert resp.status_code == 200, resp.text
    state = resp.json()["coexistence"]
    assert state["contacts"] == "done"
    assert state["history"] == "importing" and state["progress"] == 40
    assert state["disconnected"]["reason"] == "PRIMARY_INACTIVITY"
    assert "req-secret" not in resp.text


async def test_a_number_without_coexistence_shows_nothing(client, db_session):
    owner, headers = await _account(db_session, "-coex-none")
    inbox = await _whatsapp_inbox(db_session, owner, phone="+59891000077", number_id="pn-n")
    resp = await client.get(
        f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}", headers=headers
    )
    assert resp.status_code == 200
    assert "coexistence" not in resp.json()
