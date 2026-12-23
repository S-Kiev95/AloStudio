"""The chat on a customer's own site (F22): what its settings tell, who may
use it, what reaches the visitor in real time, and how the panel saves it.
The endpoints ported from Chatwoot are in ``test_widget_*_router.py``."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import func, select

from app.core import throttle
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.core.mail import wait_for_pending_mail
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.agent_bots.models import AGENT_BOT_TYPE_AI, AgentBot
from app.domains.ai_agent import gate
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations import events as ev
from app.domains.conversations import listeners
from app.domains.conversations.models import MESSAGE_TYPE_ACTIVITY, Conversation, Message
from app.domains.conversations.service import (
    MessageBuilderParams,
    create_message,
    toggle_status,
)
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.users.models import User
from app.domains.web_widget import deps
from app.domains.web_widget.presenters import sender_for_visitor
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
        "voice_seconds": 0,
        "google": False,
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


@pytest.mark.parametrize(
    ("display_name", "name", "read"),
    [
        (None, "rosa@floreria.example", ""),
        ("Rosa", "rosa@floreria.example", "Rosa"),
        ("rosa@floreria.example", "Rosa López", "Rosa López"),
    ],
)
def test_the_visitor_never_reads_an_agents_email(display_name, name, read):
    """Some never filled in their name: what is there is how they sign in."""
    agent = User(display_name=display_name, name=name)
    assert sender_for_visitor(agent) == {"type": "agent", "name": read}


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


# ---------------------------------------------------------------------------
# The code that proves their email
# ---------------------------------------------------------------------------
@pytest.fixture
async def mailed():
    """The mails with codes; forgets how many each address got."""
    redis = throttle._redis()

    async def forget() -> None:
        keys = [key async for key in redis.scan_iter("throttle:widget:code*")]
        if keys:
            await redis.delete(*keys)

    await forget()
    with patch("app.core.mail.aiosmtplib.send", new_callable=AsyncMock) as send:
        yield send
    await forget()


async def _ask_code(client, widget, mailed, email: str, token: str | None = None):
    """``(challenge, code)`` of a code sent to ``email``."""
    resp = await client.post(
        _url("verification", widget),
        json={"email": email, "locale": "es"},
        headers={"X-Auth-Token": token} if token else {},
    )
    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == {"challenge"}
    await wait_for_pending_mail()
    mail = mailed.call_args.args[0]
    assert mail["To"] == email.lower()
    return resp.json()["challenge"], mail["Subject"].split()[0]


async def _verify(client, widget, mailed, email: str, token: str | None = None) -> dict[str, Any]:
    challenge, code = await _ask_code(client, widget, mailed, email, token)
    resp = await client.post(
        _url("verification/confirm", widget),
        json={"challenge": challenge, "code": code},
        headers={"X-Auth-Token": token} if token else {},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _say(client, widget, token: str, content: str, **contact: str) -> None:
    resp = await client.post(
        _url("messages", widget),
        json={"message": {"content": content}, "contact": contact},
        headers={"X-Auth-Token": token},
    )
    assert resp.status_code == 200, resp.text


async def _read(client, widget, token: str) -> tuple[dict[str, Any], list[str]]:
    resp = await client.get(_url("messages", widget), headers={"X-Auth-Token": token})
    body = resp.json()
    return body["meta"], [m["content"] for m in body["payload"]]


async def test_a_verified_visitor_joins_their_contact_on_any_device(
    client, db_session, chat, mailed
):
    owner, _, widget = chat
    ana = Contact(account_id=owner.account.id, name="Ana Pérez", email="ana@example.com")
    db_session.add(ana)
    await db_session.flush()

    phone = (await _start(client, widget))["auth_token"]
    await _say(client, widget, phone, "Desde el celular", name="Anita")
    assert (await _read(client, widget, phone))[0]["verified"] is False
    before = (await db_session.exec(select(func.count()).select_from(Contact))).one()
    session = await _verify(client, widget, mailed, "Ana@Example.com", phone)
    assert session["auth_token"] and session["contact"]["id"] == ana.id
    # The record the chat had made is now hers, which keeps its name.
    assert (await db_session.exec(select(func.count()).select_from(Contact))).one() == before - 1
    await db_session.refresh(ana)
    assert ana.name == "Ana Pérez"

    # Another device that already wrote: one thread with both.
    laptop = (await _start(client, widget))["auth_token"]
    await _say(client, widget, laptop, "Desde la compu")
    laptop = (await _verify(client, widget, mailed, "ana@example.com", laptop))["auth_token"]
    for token in (phone, laptop):
        meta, thread = await _read(client, widget, token)
        assert meta["verified"] is True
        assert thread == ["Desde el celular", "Desde la compu"]

    # And one without a word yet: no contact is left behind, and what they
    # write goes on with the last conversation.
    tablet = await _verify(client, widget, mailed, "ana@example.com")
    assert tablet["contact"]["id"] == ana.id
    conversations = select(func.count()).select_from(Conversation)
    before = (await db_session.exec(conversations)).one()
    await _say(client, widget, tablet["auth_token"], "Desde la tablet")
    assert (await db_session.exec(conversations)).one() == before
    for token in (phone, laptop, tablet["auth_token"]):
        assert (await _read(client, widget, token))[1] == [
            "Desde el celular",
            "Desde la compu",
            "Desde la tablet",
        ]


async def test_a_code_works_once_for_its_chat_and_few_tries(client, db_session, chat, mailed):
    _, _, widget = chat

    async def confirm(challenge: str, code: str) -> tuple[int, Any]:
        resp = await client.post(
            _url("verification/confirm", widget), json={"challenge": challenge, "code": code}
        )
        return resp.status_code, resp.json().get("code")

    contacts = select(func.count()).select_from(Contact)
    before = (await db_session.exec(contacts)).one()
    challenge, code = await _ask_code(client, widget, mailed, "ana@example.com")
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    assert await confirm(challenge, wrong) == (422, "wrong_code")
    assert await confirm("otro", code) == (422, "wrong_code")
    assert (await db_session.exec(contacts)).one() == before
    assert (await confirm(challenge, code))[0] == 200
    assert await confirm(challenge, code) == (422, "wrong_code")

    challenge, code = await _ask_code(client, widget, mailed, "ana@example.com")
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    for _ in range(throttle.CODE_TRIES):
        await confirm(challenge, wrong)
    assert await confirm(challenge, code) == (422, "wrong_code")


@pytest.mark.parametrize(
    "email", ["", "ana", "<ana@example.com>", "Ana <ana@example.com>", "luis,ana@example.com"]
)
async def test_a_code_goes_to_one_plain_address(client, chat, mailed, email):
    _, _, widget = chat
    resp = await client.post(_url("verification", widget), json={"email": email})
    assert (resp.status_code, resp.json()["code"]) == (422, "invalid_email")
    mailed.assert_not_called()


async def test_the_mail_carries_no_link_of_the_business(client, db_session, chat, mailed):
    """Anybody can have it sent to anybody: not a way to send them a page."""
    _, _, widget = chat
    widget.welcome_title = "Rosa S.R.L. 24/7 en https://mala.example/ya"
    db_session.add(widget)
    await db_session.flush()
    _, code = await _ask_code(client, widget, mailed, "ana@example.com")
    mail = mailed.call_args.args[0]
    plain, html = (part.get_content() for part in mail.iter_parts())
    # In the page each number is in its own slot.
    assert "".join(re.findall(r">(\d)</td>", html)) == code
    for text in (mail["Subject"], plain, html):
        assert (text is html or code in text) and "Rosa S.R.L. 24/7 en" in text
        assert "mala.example" not in text and "://" not in text


async def test_the_mail_looks_like_the_chat(client, db_session, chat, mailed):
    _, _, widget = chat
    widget.welcome_title = "Pan <b>& Cía</b>"
    for color, ink in (("#1f93ff", "#ffffff"), ("#ffe14d", "#15171c")):
        widget.widget_color = color
        db_session.add(widget)
        await db_session.flush()
        await _ask_code(client, widget, mailed, "ana@example.com")
        html = mailed.call_args.args[0].get_body(("html",)).get_content()
        assert f'bgcolor="{color}"' in html and f"color:{ink};font-size:18px" in html
        assert "Pan &lt;b&gt;&amp; Cía&lt;/b&gt;" in html


async def test_one_mailbox_gets_few_codes(client, chat, mailed):
    _, _, widget = chat
    for _ in range(throttle.CODES_PER_EMAIL):
        await _ask_code(client, widget, mailed, "ana@example.com")
    resp = await client.post(_url("verification", widget), json={"email": "ana@example.com"})
    assert resp.status_code == 429


async def _lines(db_session, contact_id: int) -> str:
    """What the team reads, and the visitor doesn't, in their conversations."""
    rows = await db_session.exec(
        select(Message.content)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.contact_id == contact_id,
            Message.message_type == MESSAGE_TYPE_ACTIVITY,
        )
    )
    return "\n".join(content or "" for content in rows.all())


async def test_who_only_typed_an_email_does_not_keep_it(client, db_session, chat, mailed):
    """Otherwise their chat would share the record of the one who proved it."""
    _, _, widget = chat
    stranger = await _start(client, widget)
    await _say(client, widget, stranger["auth_token"], "Hola", email="ana@example.com")
    ana = (await _start(client, widget))["auth_token"]
    await _say(client, widget, ana, "Soy Ana", name="Ana")
    ana = await _verify(client, widget, mailed, "ana@example.com", ana)
    assert ana["contact"]["id"] != stranger["contact"]["id"]
    typed = await db_session.get(Contact, stranger["contact"]["id"])
    await db_session.refresh(typed)
    assert typed.email is None and not typed.email_is_only_told
    assert (await _read(client, widget, ana["auth_token"]))[1] == ["Soy Ana"]
    # The team can join them, and reads it on both sides.
    assert f"Ana (#{ana['contact']['id']})" in await _lines(db_session, typed.id)
    assert f"(#{typed.id})" in await _lines(db_session, ana["contact"]["id"])


async def test_an_email_said_to_an_ai_proves_nothing_either(client, db_session, chat, mailed):
    """A customer of another channel: their name is theirs, not the address."""
    owner, _, widget = chat
    told = Contact(
        account_id=owner.account.id,
        name="Luis",
        phone_number="+59899123456",
        email="ana@example.com",
        additional_attributes={"email_from_ai": True, "told_email": "ana@example.com"},
    )
    db_session.add(told)
    await db_session.flush()
    ana = await _verify(client, widget, mailed, "ana@example.com")
    assert ana["contact"]["id"] != told.id
    await db_session.refresh(told)
    assert told.email is None

    # Unless the team wrote it: then it is the business who says so.
    told.email = "luis@example.com"
    db_session.add(told)
    await db_session.flush()
    assert (await _verify(client, widget, mailed, "luis@example.com"))["contact"]["id"] == told.id


async def test_the_address_they_prove_replaces_a_mistyped_one(client, db_session, chat, mailed):
    _, _, widget = chat
    session = await _start(client, widget)
    await _say(client, widget, session["auth_token"], "Hola", email="ana@exmaple.com")
    ana = await _verify(client, widget, mailed, "ana@example.com", session["auth_token"])
    assert ana["contact"]["id"] == session["contact"]["id"]
    contact = await db_session.get(Contact, ana["contact"]["id"])
    await db_session.refresh(contact)
    assert contact.email == "ana@example.com" and not contact.email_is_only_told
    assert "ana@exmaple.com" in await _lines(db_session, contact.id)


async def test_verifying_another_email_does_not_mix_two_customers(
    client, db_session, chat, mailed
):
    _, _, widget = chat
    token = (await _start(client, widget))["auth_token"]
    await _say(client, widget, token, "Soy Ana")
    ana = await _verify(client, widget, mailed, "ana@example.com", token)
    luis = await _verify(client, widget, mailed, "luis@example.com", ana["auth_token"])
    assert luis["contact"]["id"] != ana["contact"]["id"]
    assert (await _read(client, widget, luis["auth_token"]))[1] == []
    assert (await _read(client, widget, ana["auth_token"]))[1] == ["Soy Ana"]
    verified = select(func.count()).select_from(ContactInbox).where(
        ContactInbox.contact_id == ana["contact"]["id"]
    )
    assert (await db_session.exec(verified)).one() == 1


async def test_a_blocked_visitor_cannot_verify(client, db_session, chat, mailed):
    _, _, widget = chat
    session = await _start(client, widget)
    contact = await db_session.get(Contact, session["contact"]["id"])
    contact.blocked = True
    db_session.add(contact)
    await db_session.flush()
    resp = await client.post(
        _url("verification", widget),
        json={"email": "ana@example.com"},
        headers={"X-Auth-Token": session["auth_token"]},
    )
    assert resp.status_code == 403
    mailed.assert_not_called()
