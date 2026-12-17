"""The chat on a customer's own site (F22): what its settings tell, who may
use it, what reaches the visitor in real time, and how the panel saves it.
The endpoints ported from Chatwoot are in ``test_widget_*_router.py``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import func, select

from app.core import throttle
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.agent_bots.models import AGENT_BOT_TYPE_AI, AgentBot
from app.domains.ai_agent import gate
from app.domains.contacts.models import Contact
from app.domains.conversations import events as ev
from app.domains.conversations import listeners
from app.domains.conversations.models import Conversation
from app.domains.conversations.service import (
    MessageBuilderParams,
    create_message,
    toggle_status,
)
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.web_widget import deps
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


@pytest.fixture
async def chat(db_session):
    """``(owner, inbox, widget)`` of a business with a website chat."""
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="admin@webchat.example.com",
            account_name="Florería Rosa",
            user_full_name="Rosa",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    built = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="Web vieja (no usar)",
            channel_type="web_widget",
            channel_params={"website_url": "https://floreria.example"},
        ),
    ).perform()
    return owner, built.inbox, built.channel


def _url(path: str, widget) -> str:
    return f"/api/v1/widget/{path}?website_token={widget.website_token}"


async def _start(client, widget) -> dict[str, Any]:
    resp = await client.post(_url("config", widget))
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# GET /widget/settings
# ---------------------------------------------------------------------------
async def test_settings_tell_the_look_and_write_nothing(client, db_session, chat):
    _, _, widget = chat
    before = (await db_session.exec(select(func.count()).select_from(Contact))).one()
    address = _url("settings", widget)
    # Read from the database, as in real life: not the objects made above.
    db_session.expunge_all()

    resp = await client.get(address)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        # The business's name, never the inbox's, which is the team's.
        "title": "Florería Rosa",
        "tagline": "",
        "color": "#2f5bf0",
        "greeting": "",
        "ai": False,
        "closed": False,
        "closed_message": "",
        "fields": [],
        "attachments": True,
        "end_conversation": True,
        "allowed_domains": [],
        "position": "right",
        "launcher_text": "",
        "locale": "auto",
        "theme": "light",
    }
    assert (await db_session.exec(select(func.count()).select_from(Contact))).one() == before


async def test_settings_say_when_they_are_closed(client, db_session, chat, monkeypatch):
    _, inbox, widget = chat
    inbox.working_hours_enabled = True
    inbox.out_of_office_message = "Volvemos el lunes."
    db_session.add(inbox)
    await db_session.flush()
    monkeypatch.setattr("app.domains.working_hours.service.open_at", lambda **_: False)

    body = (await client.get(_url("settings", widget))).json()
    assert (body["closed"], body["closed_message"]) == (True, "Volvemos el lunes.")

    # With the AI answering at that hour, «closed» would not be true.
    async def _ai(_session, _inbox):
        return AgentBot(name="Rosi", bot_type=AGENT_BOT_TYPE_AI)

    monkeypatch.setattr(gate, "taker_for", _ai)
    body = (await client.get(_url("settings", widget))).json()
    assert (body["ai"], body["closed"], body["closed_message"]) == (True, False, "")


async def test_no_chat_for_an_account_that_stopped_paying(client, chat, monkeypatch):
    _, _, widget = chat
    visitor = await _start(client, widget)

    async def _unpaid(_session, _account_id):
        return False

    monkeypatch.setattr(deps, "has_paid_access", _unpaid)
    assert (await client.get(_url("settings", widget))).status_code == 404
    assert (await client.post(_url("config", widget))).status_code == 404
    resp = await client.post(
        _url("messages", widget),
        json={"message": {"content": "hola"}},
        headers={"X-Auth-Token": visitor["auth_token"]},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Limits: the endpoints are public
# ---------------------------------------------------------------------------
async def test_new_visitors_and_messages_have_a_limit(client, chat, monkeypatch):
    _, _, widget = chat
    visitor = await _start(client, widget)
    counted: list[str] = []

    async def _full(action, *, inbox_id, address):
        counted.append(action)
        return False

    monkeypatch.setattr("app.domains.web_widget.router.allow_widget", _full)
    refused = await client.post(_url("config", widget))
    assert refused.status_code == 429
    assert refused.json()["code"] == "too_many_requests"
    token = {"X-Auth-Token": visitor["auth_token"]}
    # Who already has a session isn't a new visitor.
    assert (await client.post(_url("config", widget), headers=token)).status_code == 200
    resp = await client.post(
        _url("messages", widget), json={"message": {"content": "hola"}}, headers=token
    )
    assert resp.status_code == 429
    assert counted == ["visitor", "message"]


async def test_the_limit_counts_by_address_and_by_inbox(monkeypatch):
    monkeypatch.setitem(throttle.WIDGET_LIMITS, "visitor", (2, 3, 60))
    inbox_id = -22  # nobody's: the keys of this test only
    redis = throttle._redis()
    try:
        ours = {"inbox_id": inbox_id, "address": "203.0.113.7"}
        assert [await throttle.allow_widget("visitor", **ours) for _ in range(3)] == [
            True,
            True,
            False,
        ]
        # The inbox's own ceiling holds with another address, or none.
        assert await throttle.allow_widget("visitor", inbox_id=inbox_id, address=None)
        assert not await throttle.allow_widget("visitor", inbox_id=inbox_id, address="203.0.113.8")
    finally:
        keys = [key async for key in redis.scan_iter(f"throttle:widget:visitor:{inbox_id}*")]
        await redis.delete(*keys)


# ---------------------------------------------------------------------------
# In real time
# ---------------------------------------------------------------------------
class _Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[list[str], str, dict[str, Any]]] = []

    async def publish(self, channels, event, data) -> int:
        self.sent.append((list(channels), event, data))
        return len(channels)

    def to(self, token: str) -> list[tuple[str, dict[str, Any]]]:
        return [(event, data) for tokens, event, data in self.sent if token in tokens]


@pytest.fixture
def cable(monkeypatch) -> _Recorder:
    """What goes out, without waiting for a commit that a test never makes."""
    recorder = _Recorder()

    async def _broadcaster():
        return recorder

    monkeypatch.setattr(listeners, "get_broadcaster", _broadcaster)
    monkeypatch.setattr(listeners, "_publish_after_commit", lambda *_: False)
    return recorder


async def test_the_visitor_hears_only_what_they_can_see(client, db_session, chat, cable):
    owner, _, widget = chat
    visitor = await _start(client, widget)
    await client.post(
        _url("messages", widget),
        json={"message": {"content": "hola"}},
        headers={"X-Auth-Token": visitor["auth_token"]},
    )
    conv = (await db_session.exec(select(Conversation))).one()
    cable.sent.clear()

    for text, private in (("Cobrale el envío", True), ("¡Hola!", False)):
        await create_message(
            db_session,
            conversation=conv,
            params=MessageBuilderParams(content=text, private=private),
            user_id=owner.user.id,
        )
    await db_session.refresh(conv)
    for private in (True, False):
        await ev.dispatcher.dispatch(
            db_session,
            ev.CONVERSATION_TYPING_ON,
            conversation=conv,
            user=owner.user,
            is_private=private,
        )
    await toggle_status(db_session, conversation=conv, status="resolved")

    heard = cable.to(visitor["pubsub_token"])
    assert [event for event, _ in heard] == [
        ev.MESSAGE_CREATED,
        ev.CONVERSATION_TYPING_ON,
        ev.CONVERSATION_STATUS_CHANGED,
    ]
    message, typing, status = (data for _, data in heard)
    sender = {"type": "agent", "name": "Rosa"}
    assert set(message) == {"id", "content", "message_type", "created_at", "sender", "attachments"}
    assert (message["content"], message["sender"]) == ("¡Hola!", sender)
    assert typing == {"sender": sender}
    assert status == {"status": "resolved", "contact_last_seen_at": None}
    # The team still gets the whole thing, note included.
    panel = [
        data["content"]
        for event, data in cable.to(owner.user.pubsub_token)
        if event == ev.MESSAGE_CREATED
    ]
    assert "Cobrale el envío" in panel


async def test_the_ai_signs_as_an_ai(client, db_session, chat, cable):
    owner, _, widget = chat
    bot = AgentBot(account_id=owner.account.id, name="Rosi", bot_type=AGENT_BOT_TYPE_AI)
    db_session.add(bot)
    await db_session.flush()
    visitor = await _start(client, widget)
    await client.post(
        _url("messages", widget),
        json={"message": {"content": "hola"}},
        headers={"X-Auth-Token": visitor["auth_token"]},
    )
    conv = (await db_session.exec(select(Conversation))).one()
    await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(content="¡Hola! Soy Rosi"),
        user_id=None,
        agent_bot_id=bot.id,
    )
    _, answer = cable.to(visitor["pubsub_token"])[-1]
    assert answer["sender"] == {"type": "ai", "name": "Rosi"}


# ---------------------------------------------------------------------------
# Ajustes → Bandejas de entrada
# ---------------------------------------------------------------------------
async def _save(client, db_session, chat, channel: dict[str, Any], **inbox_fields):
    owner, inbox, _ = chat
    headers, owner.user.tokens = create_new_auth_token(
        user_tokens=owner.user.tokens, uid=owner.user.uid
    )
    db_session.add(owner.user)
    await db_session.flush()
    return await client.patch(
        f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}",
        json={**inbox_fields, "channel": channel},
        headers=headers.as_response_headers(),
    )


async def test_the_panel_saves_the_look_and_gives_the_code(client, db_session, chat):
    _, _, widget = chat
    resp = await _save(
        client,
        db_session,
        chat,
        {
            "widget_color": "#7C3AED",
            "welcome_title": "  Florería   Rosa ",
            "welcome_tagline": "Te respondemos en el día",
            "selected_feature_flags": ["attachments"],
            "pre_chat_form_enabled": True,
            "pre_chat_form_options": {
                "pre_chat_fields": [
                    {"name": "fullName", "enabled": True, "required": True},
                    {"name": "emailAddress", "enabled": False, "required": False},
                    {"name": "cedula", "enabled": True, "required": True},
                ]
            },
            "allowed_domains": "https://www.Floreria.example/contacto, ñandu.example\nlocalhost:8080",
            "appearance": {"position": "left", "theme": "auto", "launcher_text": "Escribinos"},
        },
        greeting_enabled=True,
        greeting_message="¡Hola! ¿Qué flores buscás?",
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["website_token"] == widget.website_token
    assert body["web_widget_script"].endswith(
        f'/widget/{widget.website_token}/chat.js" async></script>'
    )
    assert body["selected_feature_flags"] == ["attachments"]

    seen = (await client.get(_url("settings", widget))).json()
    assert seen["title"] == "Florería Rosa"
    assert seen["color"] == "#7C3AED"
    assert seen["greeting"] == "¡Hola! ¿Qué flores buscás?"
    assert (seen["attachments"], seen["end_conversation"]) == (True, False)
    assert seen["fields"] == [{"name": "name", "required": True}]
    assert seen["allowed_domains"] == ["floreria.example", "xn--andu-fqa.example", "localhost:8080"]
    assert (seen["position"], seen["theme"], seen["locale"]) == ("left", "auto", "auto")
    assert seen["launcher_text"] == "Escribinos"


@pytest.mark.parametrize(
    ("channel", "field"),
    [
        ({"widget_color": "red;background:url(//evil)"}, "widget_color"),
        ({"website_url": "  "}, "website_url"),
        ({"allowed_domains": "floreria.example, mi negocio"}, "allowed_domains"),
        ({"appearance": {"position": "top"}}, "position"),
        ({"appearance": {"locale": "xx"}}, "locale"),
    ],
)
async def test_the_panel_refuses_what_a_page_could_not_use(client, db_session, chat, channel, field):
    resp = await _save(client, db_session, chat, channel)
    assert resp.status_code == 422, resp.text
    assert resp.json()["attributes"] == [field]
    if field == "allowed_domains":
        assert (resp.json()["code"], resp.json()["domain"]) == ("invalid_domain", "mi")


async def test_one_appearance_change_keeps_the_others(client, db_session, chat):
    for change in ({"position": "left"}, {"launcher_text": "x" * 80}):
        assert (await _save(client, db_session, chat, {"appearance": change})).status_code == 200
    seen = (await client.get(_url("settings", chat[2]))).json()
    assert seen["position"] == "left"
    assert seen["launcher_text"] == "x" * 30
