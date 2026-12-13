"""«Escribiendo…» on Instagram while the AI writes (F21, step 8)."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from app.domains.conversations.models import Conversation
from app.domains.instagram import typing
from tests.integration.test_instagram_reactions import _thread

pytestmark = pytest.mark.integration

SEND = r"https://graph\.(facebook|instagram)\.com/.*/messages"


@respx.mock
async def test_shows_and_takes_away_the_dots(db_session) -> None:
    route = respx.post(url__regex=SEND).mock(return_value=httpx.Response(200, json={}))
    _s, hello = await _thread(db_session, "IG-T1", "-t1")
    conv = await db_session.get(Conversation, hello.conversation_id)

    assert await typing.start(db_session, conv) is True
    assert await typing.stop(db_session, conv) is True
    sent = [json.loads(c.request.content) for c in route.calls]
    assert sent == [
        {"recipient": {"id": "IGSID-R"}, "sender_action": "typing_on"},
        {"recipient": {"id": "IGSID-R"}, "sender_action": "typing_off"},
    ]


@respx.mock
async def test_a_refusal_or_a_dead_network_never_raises(db_session) -> None:
    _s, hello = await _thread(db_session, "IG-T2", "-t2")
    conv = await db_session.get(Conversation, hello.conversation_id)

    respx.post(url__regex=SEND).mock(return_value=httpx.Response(400, json={"error": {}}))
    assert await typing.start(db_session, conv) is False
    respx.post(url__regex=SEND).mock(side_effect=httpx.ConnectError("down"))
    assert await typing.start(db_session, conv) is False


async def test_other_channels_are_left_alone(db_session) -> None:
    from tests.integration.test_whatsapp_forms import _seed as seed_whatsapp

    _owner, _inbox, _channel, conv, _contact, _headers = await seed_whatsapp(db_session, "-t3")
    assert await typing.start(db_session, conv) is False
