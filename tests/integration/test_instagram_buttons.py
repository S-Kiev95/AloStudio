"""Buttons inside an Instagram message (F21): a button template, and the tap."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from app.core.errors import ChatwootHTTPException
from app.domains.conversations.models import MESSAGE_TYPE_OUTGOING, Message
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.instagram.incoming import process_instagram_webhook
from app.domains.instagram.sender import send_text_message_instagram
from tests.integration.test_instagram_inbound import _seed as seed_inbound
from tests.integration.test_instagram_outbound import _expected_url
from tests.integration.test_instagram_outbound import _seed as seed_outbound

pytestmark = pytest.mark.integration


@respx.mock
async def test_a_link_and_a_reply_inside_the_message(db_session) -> None:
    channel, inbox, conv, user = await seed_outbound(db_session, suffix="-btn")
    msg = Message(
        account_id=channel.account_id,
        inbox_id=inbox.id,
        conversation_id=conv.id,
        message_type=MESSAGE_TYPE_OUTGOING,
        content_type=0,
        content="Mirá las carreras",
        content_attributes={
            "instagram_buttons": [
                {"title": "Ver carreras", "url": "https://ctc.edu.uy/carreras"},
                {"title": "Hablar con alguien"},
            ]
        },
        sender_type="User",
        sender_id=user.id,
        private=False,
    )
    db_session.add(msg)
    await db_session.flush()
    route = respx.post(_expected_url(channel)).mock(
        return_value=httpx.Response(200, json={"message_id": "ig.mid.btn"})
    )

    assert await send_text_message_instagram(
        db_session, channel=channel, message=msg, to_igsid="IGSID-OUT-42"
    )

    body = json.loads(route.calls.last.request.content)
    assert body["message"] == {
        "attachment": {
            "type": "template",
            "payload": {
                "template_type": "button",
                "text": "Mirá las carreras",
                "buttons": [
                    {
                        "type": "web_url",
                        "title": "Ver carreras",
                        "url": "https://ctc.edu.uy/carreras",
                    },
                    {
                        "type": "postback",
                        "title": "Hablar con alguien",
                        "payload": "Hablar con alguien",
                    },
                ],
            },
        }
    }


async def test_buttons_meta_would_refuse_are_refused_here(db_session) -> None:
    _channel, _inbox, conv, user = await seed_outbound(db_session, suffix="-btn-bad")

    async def create(content, buttons):
        return await create_message(
            db_session,
            conversation=conv,
            params=MessageBuilderParams(
                content=content,
                message_type="outgoing",
                content_attributes={"instagram_buttons": buttons},
                private=True,
            ),
            user_id=user.id,
        )

    with pytest.raises(ChatwootHTTPException):
        await create("Hola", [{"title": str(i)} for i in range(4)])
    with pytest.raises(ChatwootHTTPException):
        await create("Hola", [{"title": "Web", "url": "javascript:alert(1)"}])
    with pytest.raises(ChatwootHTTPException):
        await create("x" * 641, [{"title": "Sí"}])
    with pytest.raises(ChatwootHTTPException):
        await create("", [{"title": "Sí"}])
    msg = await create("Hola", [{"title": " Sí ", "url": ""}, {"title": "sí"}, {"title": ""}])
    assert msg.content_attributes["instagram_buttons"] == [{"title": "Sí"}]


async def test_the_tap_on_a_button_comes_back(db_session) -> None:
    await seed_inbound(db_session, instagram_id="IG-BTN", suffix="-btn-in")
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "IG-BTN",
                "time": 1700000000,
                "messaging": [
                    {
                        "sender": {"id": "IGSID-BTN"},
                        "recipient": {"id": "IG-BTN"},
                        "timestamp": 1700000001,
                        "postback": {
                            "mid": "ig.mid.postback",
                            "title": "Hablar con alguien",
                            "payload": "Hablar con alguien",
                        },
                    }
                ],
            }
        ],
    }

    out = await process_instagram_webhook(db_session, payload=payload)
    again = await process_instagram_webhook(db_session, payload=payload)

    assert len(out) == 1 and again == []
    assert out[0].content == "Hablar con alguien"
    assert out[0].content_attributes["postback"] == {"payload": "Hablar con alguien"}


async def test_the_accounts_own_tap_is_its_own_message(db_session) -> None:
    """Both sides can be ours: Meta tells the tapping account too."""
    from app.domains.conversations.models import MESSAGE_TYPE_OUTGOING as OUT

    await seed_inbound(db_session, instagram_id="IG-OWN", suffix="-btn-own")
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "IG-OWN",
                "time": 1700000000,
                "messaging": [
                    {
                        "sender": {"id": "IG-OWN"},
                        "recipient": {"id": "OTHER-BUSINESS"},
                        "timestamp": 1700000001,
                        "postback": {"mid": "ig.mid.own", "title": "Hablar", "payload": "Hablar"},
                    }
                ],
            }
        ],
    }

    out = await process_instagram_webhook(db_session, payload=payload)

    assert len(out) == 1
    assert out[0].message_type == OUT
    assert out[0].content_attributes == {"external_echo": True}
