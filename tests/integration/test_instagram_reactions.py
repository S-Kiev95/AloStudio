"""Reactions on Instagram messages (F21)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.conversations.models import Conversation, Message
from app.domains.instagram import connect_service as csvc
from app.domains.instagram.incoming import process_instagram_webhook
from app.main import app
from tests.integration.test_instagram_inbound import _seed as seed_inbound

pytestmark = pytest.mark.integration

GRAPH = "https://graph.facebook.com/v23.0"
IG_GRAPH = "https://graph.instagram.com/v23.0"


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


def _event(ig_id: str, sender: str, reaction: dict) -> dict:
    return {
        "object": "instagram",
        "entry": [
            {
                "id": ig_id,
                "time": 1700000000,
                "messaging": [
                    {
                        "sender": {"id": sender},
                        "recipient": {"id": ig_id},
                        "timestamp": 1700000002,
                        "reaction": reaction,
                    }
                ],
            }
        ],
    }


async def _thread(db_session, ig_id: str, suffix: str) -> Message:
    """The contact ``IGSID-R`` writes ``ig.mid.hello{suffix}``."""
    seeded = await seed_inbound(db_session, instagram_id=ig_id, suffix=suffix)
    hello = _event(ig_id, "IGSID-R", {})
    hello["entry"][0]["messaging"][0].pop("reaction")
    hello["entry"][0]["messaging"][0]["message"] = {"mid": f"ig.mid.hello{suffix}", "text": "hola"}
    out = await process_instagram_webhook(db_session, payload=hello)
    return seeded, out[0]


async def _reload(db_session, message: Message) -> dict:
    await db_session.refresh(message)
    return dict(message.content_attributes or {})


async def test_the_contacts_reaction_lands_on_the_message(db_session) -> None:
    _s, msg = await _thread(db_session, "IG-R1", "-r1")

    out = await process_instagram_webhook(
        db_session,
        payload=_event(
            "IG-R1",
            "IGSID-R",
            {"mid": "ig.mid.hello-r1", "action": "react", "reaction": "love", "emoji": "❤️"},
        ),
    )
    attrs = await _reload(db_session, msg)
    count = len(
        (
            await db_session.exec(
                Message.__table__.select().where(Message.conversation_id == msg.conversation_id)
            )
        ).all()
    )

    assert out == []
    assert attrs["reactions"] == {"contact": "❤️"}
    assert count == 1  # no new message

    await process_instagram_webhook(
        db_session,
        payload=_event("IG-R1", "IGSID-R", {"mid": "ig.mid.hello-r1", "action": "unreact"}),
    )
    assert (await _reload(db_session, msg))["reactions"] == {}


async def test_the_accounts_own_reaction_is_the_business_side(db_session) -> None:
    _s, msg = await _thread(db_session, "IG-R2", "-r2")

    await process_instagram_webhook(
        db_session,
        payload=_event(
            "IG-R2",
            "IG-R2-SELF",
            {"mid": "ig.mid.hello-r2", "action": "react", "reaction": "other", "emoji": "😂"},
        ),
    )

    assert (await _reload(db_session, msg))["reactions"] == {"business": "😂"}


async def test_a_reaction_to_an_unknown_message_is_ignored(db_session) -> None:
    await _thread(db_session, "IG-R3", "-r3")
    out = await process_instagram_webhook(
        db_session,
        payload=_event("IG-R3", "IGSID-R", {"mid": "ig.mid.nope", "action": "react", "emoji": "❤️"}),
    )
    assert out == []


@respx.mock
async def test_react_and_take_it_back_from_the_inbox(client, db_session) -> None:
    (channel, _inbox), msg = await _thread(db_session, "IG-R4", "-r4")
    await csvc.record_connection(
        db_session, channel_instagram_id=channel.id, login_type="instagram"
    )
    conv = await db_session.get(Conversation, msg.conversation_id)
    headers = await _headers(db_session, conv.account_id)
    route = respx.post(f"{IG_GRAPH}/me/messages").mock(
        return_value=httpx.Response(200, json={"recipient_id": "IGSID-R"})
    )
    url = f"/api/v1/accounts/{conv.account_id}/conversations/{conv.display_id}/messages/{msg.id}/reaction"

    resp = await client.post(url, headers=headers, json={"emoji": "🔥"})
    gone = await client.post(url, headers=headers, json={"emoji": ""})

    assert resp.status_code == 200, resp.text
    assert resp.json()["content_attributes"]["reactions"] == {"business": "🔥"}
    assert json.loads(route.calls[0].request.content) == {
        "recipient": {"id": "IGSID-R"},
        "sender_action": "react",
        "payload": {"message_id": "ig.mid.hello-r4", "reaction": "🔥"},
    }
    assert json.loads(route.calls[1].request.content)["sender_action"] == "unreact"
    assert gone.json()["content_attributes"]["reactions"] == {}


async def _headers(db_session, account_id: int) -> dict:
    from sqlmodel import select

    from app.domains.users.models import AccountUser, User

    au = (
        await db_session.exec(select(AccountUser).where(AccountUser.account_id == account_id))
    ).first()
    user = await db_session.get(User, au.user_id)
    headers, tokens = create_new_auth_token(user_tokens=user.tokens, uid=user.uid)
    user.tokens = tokens
    db_session.add(user)
    await db_session.flush()
    return headers.as_response_headers()
