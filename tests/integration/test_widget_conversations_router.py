"""Integration tests for the widget conversation + message endpoints
(``/api/v1/widget/conversations*`` + ``/api/v1/widget/messages*``).

Anchors:
  reference/chatwoot/app/controllers/api/v1/widget/conversations_controller.rb
  reference/chatwoot/app/controllers/api/v1/widget/messages_controller.rb
  reference/chatwoot/app/controllers/api/v1/widget/base_controller.rb

Coverage:
  * GET /widget/conversations: null when none, last conversation when present.
  * POST /widget/messages auto-creates the conversation, sends incoming,
    returns the message push-event shape with sender=contact.
  * GET /widget/messages: empty when no conversation, paginated otherwise.
  * update_last_seen, toggle_typing, toggle_status (with end_conversation
    flag gate).
  * F22: what the visitor types about themselves, the limits of a message,
    and an answer that carries only what their window shows.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact
from app.domains.conversations.models import (
    CONVERSATION_STATUS_RESOLVED,
    MESSAGE_TYPE_ACTIVITY,
    MESSAGE_TYPE_INCOMING,
    Conversation,
    Message,
)
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.inboxes.models import WebWidget
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.main import app

pytestmark = pytest.mark.integration


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


async def _seed_widget(db_session, *, end_conversation: bool = True):
    """Create a fresh account + WebWidget inbox.

    The widget defaults to feature_flags=7 which enables
    end_conversation. To exercise the gate we toggle the bit off.
    """
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="admin@conv-w.example.com",
            account_name="ConvW",
            user_full_name="ConvW Admin",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="Widget",
            channel_type="web_widget",
            channel_params={"website_url": "https://example.com"},
        ),
    ).perform()
    web_widget = result.channel
    assert isinstance(web_widget, WebWidget)
    if not end_conversation:
        # Drop bit 3 (end_conversation).
        web_widget.feature_flags &= ~(1 << 2)
        db_session.add(web_widget)
        await db_session.flush()
        await db_session.refresh(web_widget)
    return owner, result.inbox, web_widget


async def _bootstrap_widget(client, ww: WebWidget) -> str:
    """Hit /widget/config to mint a contact + token. Returns the JWT."""
    resp = await client.post(
        f"/api/v1/widget/config?website_token={ww.website_token}"
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["auth_token"]


async def _say(client, ww: WebWidget, token: str, content: str = "hola", **payload):
    return await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": content}, **payload},
        headers={"X-Auth-Token": token},
    )


async def _visitor(db_session) -> Contact:
    newest = select(Contact).order_by(Contact.id.desc()).limit(1)
    return (await db_session.exec(newest)).one()


async def _activity(db_session) -> list[str]:
    rows = await db_session.exec(
        select(Message.content)
        .where(Message.message_type == MESSAGE_TYPE_ACTIVITY)
        .order_by(Message.id)
    )
    return list(rows.all())


# ---------------------------------------------------------------------------
# /widget/conversations  (index)
# ---------------------------------------------------------------------------
async def test_conversations_index_null_when_visitor_has_none(
    client, db_session
):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    resp = await client.get(
        f"/api/v1/widget/conversations?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    assert resp.json() is None


async def test_conversations_index_returns_last_conversation(
    client, db_session
):
    """After a /widget/messages POST creates a conversation, the index
    returns that conversation's push-event shape."""
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    create = await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "Hello"}},
        headers={"X-Auth-Token": token},
    )
    assert create.status_code == 200, create.text

    resp = await client.get(
        f"/api/v1/widget/conversations?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    # Nothing else: not the labels, the assignee or the last private note.
    assert resp.json() == {"status": "open", "contact_last_seen_at": None}


# ---------------------------------------------------------------------------
# /widget/messages
# ---------------------------------------------------------------------------
async def test_messages_create_auto_creates_conversation(
    client, db_session
):
    """First /widget/messages POST mints a conversation + sends an
    incoming message whose sender is the contact."""
    _, inbox, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)

    resp = await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={
            "message": {
                "content": "Need help with billing",
                "echo_id": "client-xyz",
                "referer_url": "https://example.com/pricing?email=ana%40example.com#form",
            }
        },
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["content"] == "Need help with billing"
    assert body["echo_id"] == "client-xyz"
    # Wire ``message_type`` is the integer (incoming = 0).
    assert body["message_type"] == MESSAGE_TYPE_INCOMING
    assert body["conversation"]["status"] == "open"

    # DB state: one conversation, one message, sender_type=Contact.
    conv = (
        await db_session.exec(
            select(Conversation).where(
                Conversation.contact_inbox_id == None  # noqa: E711
            )
        )
    ).first()
    # The contact_inbox_id IS set; the above is a defensive shape check
    # — find by inbox id instead.
    conv = (
        await db_session.exec(
            select(Conversation).where(Conversation.inbox_id == inbox.id)
        )
    ).first()
    assert conv is not None
    msgs = list(
        (
            await db_session.exec(
                select(Message).where(Message.conversation_id == conv.id)
            )
        ).all()
    )
    assert len(msgs) == 1
    assert msgs[0].sender_type == "Contact"
    # The page they wrote from, without what may be personal in its address;
    # on the contact too, where the team sees how they arrived.
    assert (conv.additional_attributes or {}).get("referer") == "https://example.com/pricing"
    contact = await db_session.get(Contact, conv.contact_id)
    await db_session.refresh(contact)
    assert (contact.source_channel, contact.source_detail) == ("web", "https://example.com/pricing")


async def test_what_they_typed_before_the_chat_goes_on_their_record(client, db_session):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    resp = await _say(
        client,
        ww,
        token,
        contact={"name": " Ana  Pérez ", "email": "ANA@example.com", "phone_number": "+598 99 123 456"},
    )
    assert resp.status_code == 200, resp.text
    contact = await _visitor(db_session)
    assert (contact.name, contact.email, contact.phone_number) == (
        "Ana Pérez",
        "ana@example.com",
        "+59899123456",
    )
    assert await _activity(db_session) == []


async def test_what_could_not_be_saved_is_left_for_the_team(client, db_session):
    """An email that is somebody else's and a phone without its country: the
    team reads them in the conversation, the visitor is told nothing. The
    same with an email that isn't one, which never stops the message."""
    owner, _, ww = await _seed_widget(db_session)
    db_session.add(Contact(account_id=owner.account.id, name="Ana", email="ana@example.com"))
    await db_session.flush()
    token = await _bootstrap_widget(client, ww)

    resp = await _say(
        client, ww, token, contact={"email": "ana@example.com", "phone_number": "099 123 456"}
    )

    assert resp.status_code == 200, resp.text
    assert "ana" not in resp.text.lower()
    notes = await _activity(db_session)
    assert len(notes) == 2
    assert "ana@example.com" in notes[0] and "Ana (#" in notes[0]
    assert "099 123 456" in notes[1]
    thread = await client.get(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert [m["content"] for m in thread.json()["payload"]] == ["hola"]

    resp = await _say(client, ww, token, "¿están?", contact={"email": "ana@"})
    assert resp.status_code == 200, resp.text
    assert "ana@." in (await _activity(db_session))[2]


@pytest.mark.parametrize("content", ["", "   ", "\x00", "a" * 4001])
async def test_an_empty_or_endless_message_is_refused(client, db_session, content):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    resp = await _say(client, ww, token, content)
    assert resp.status_code == 422, resp.text
    # Nor does it leave an empty conversation in the inbox.
    assert (await db_session.exec(select(Conversation))).first() is None


async def test_a_blocked_contact_cannot_write(client, db_session):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    contact = await _visitor(db_session)
    contact.blocked = True
    db_session.add(contact)
    await db_session.flush()
    assert (await _say(client, ww, token)).status_code == 403


async def test_messages_create_appends_to_existing_conversation(
    client, db_session
):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)

    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "First"}},
        headers={"X-Auth-Token": token},
    )
    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "Second"}},
        headers={"X-Auth-Token": token},
    )

    convs = list(
        (
            await db_session.exec(select(Conversation))
        ).all()
    )
    assert len(convs) == 1
    msgs = list(
        (
            await db_session.exec(
                select(Message).where(Message.conversation_id == convs[0].id)
            )
        ).all()
    )
    contents = sorted(m.content for m in msgs)
    assert contents == ["First", "Second"]


async def test_messages_index_empty_when_no_conversation(client, db_session):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    resp = await client.get(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["payload"] == []
    # The token to listen with and who they are; no conversation's state yet.
    assert set(body["meta"]) == {"pubsub_token", "verified"}


async def test_messages_index_returns_messages_oldest_first(
    client, db_session
):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    for n in range(3):
        await client.post(
            f"/api/v1/widget/messages?website_token={ww.website_token}",
            json={"message": {"content": f"msg-{n}"}},
            headers={"X-Auth-Token": token},
        )
    resp = await client.get(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    payload = resp.json()["payload"]
    contents = [m["content"] for m in payload]
    assert contents == ["msg-0", "msg-1", "msg-2"]


async def test_messages_index_hides_activity_lines(client, db_session):
    """Like Chatwoot's ``filter_internal_messages``: the visitor never sees
    who was assigned, priorities or the AI's notes."""
    from app.domains.conversations.activities import create_activity_message

    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "hola"}},
        headers={"X-Auth-Token": token},
    )
    conv = (await db_session.exec(select(Conversation))).first()
    assert conv is not None
    await create_activity_message(
        db_session, conversation=conv, content="La IA puso la prioridad Baja: puede esperar"
    )

    resp = await client.get(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    assert [m["content"] for m in resp.json()["payload"]] == ["hola"]


async def test_the_thread_says_who_answered_and_nothing_else(client, db_session):
    owner, _, ww = await _seed_widget(db_session)
    owner.user.display_name = "Lucía"
    db_session.add(owner.user)
    token = await _bootstrap_widget(client, ww)
    await _say(client, ww, token)
    conv = (await db_session.exec(select(Conversation))).one()
    for text, private in (("Ojo: es moroso", True), ("¡Hola! Contame", False)):
        await create_message(
            db_session,
            conversation=conv,
            params=MessageBuilderParams(content=text, private=private),
            user_id=owner.user.id,
        )

    resp = await client.get(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )

    assert resp.status_code == 200, resp.text
    assert "moroso" not in resp.text
    assert owner.user.email not in resp.text
    asked, answered = resp.json()["payload"]
    assert asked["sender"] is None
    assert answered["content"] == "¡Hola! Contame"
    assert answered["sender"] == {"type": "agent", "name": "Lucía"}


# ---------------------------------------------------------------------------
# update_last_seen / toggle_typing / toggle_status
# ---------------------------------------------------------------------------
async def test_update_last_seen_stamps_contact_last_seen_at(
    client, db_session
):
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "hello"}},
        headers={"X-Auth-Token": token},
    )

    resp = await client.post(
        f"/api/v1/widget/conversations/update_last_seen?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    conv = (await db_session.exec(select(Conversation))).first()
    assert conv is not None
    assert conv.contact_last_seen_at is not None


async def test_toggle_typing_returns_ok(client, db_session):
    """The dispatcher fan-out side-effects are covered by 4b's listener
    tests; here we just assert the endpoint accepts the call."""
    _, _, ww = await _seed_widget(db_session)
    token = await _bootstrap_widget(client, ww)
    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "hi"}},
        headers={"X-Auth-Token": token},
    )
    resp = await client.post(
        f"/api/v1/widget/conversations/toggle_typing?website_token={ww.website_token}",
        json={"typing_status": "on"},
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200


async def test_toggle_status_resolves_when_flag_enabled(
    client, db_session
):
    _, _, ww = await _seed_widget(db_session, end_conversation=True)
    token = await _bootstrap_widget(client, ww)
    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "hi"}},
        headers={"X-Auth-Token": token},
    )
    resp = await client.post(
        f"/api/v1/widget/conversations/toggle_status?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200
    conv = (await db_session.exec(select(Conversation))).first()
    assert conv is not None
    assert conv.status == CONVERSATION_STATUS_RESOLVED
    # The team sees that it was the visitor who ended it.
    assert len(await _activity(db_session)) == 1

    # Writing again opens it.
    again = await _say(client, ww, token, "una cosa más")
    assert again.json()["conversation"]["status"] == "open"


async def test_toggle_status_403_when_flag_disabled(client, db_session):
    """Mirror Rails ``return head :forbidden unless @web_widget.end_conversation?``."""
    _, _, ww = await _seed_widget(db_session, end_conversation=False)
    token = await _bootstrap_widget(client, ww)
    await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        json={"message": {"content": "hi"}},
        headers={"X-Auth-Token": token},
    )
    resp = await client.post(
        f"/api/v1/widget/conversations/toggle_status?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 403
