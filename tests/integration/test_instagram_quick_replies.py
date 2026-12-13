"""Quick replies on Instagram (F21): sent under a text, the tap read back."""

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
from tests.integration.test_instagram_inbound import _msg_payload
from tests.integration.test_instagram_inbound import _seed as seed_inbound
from tests.integration.test_instagram_outbound import _expected_url
from tests.integration.test_instagram_outbound import _seed as seed_outbound

pytestmark = pytest.mark.integration


@respx.mock
async def test_the_options_go_under_the_text(db_session) -> None:
    channel, inbox, conv, user = await seed_outbound(db_session, suffix="-qr")
    msg = Message(
        account_id=channel.account_id,
        inbox_id=inbox.id,
        conversation_id=conv.id,
        message_type=MESSAGE_TYPE_OUTGOING,
        content_type=0,
        content="¿Qué te interesa?",
        content_attributes={"quick_replies": ["Precios", "Horarios"]},
        sender_type="User",
        sender_id=user.id,
        private=False,
    )
    db_session.add(msg)
    await db_session.flush()
    route = respx.post(_expected_url(channel)).mock(
        return_value=httpx.Response(200, json={"message_id": "ig.mid.qr"})
    )

    assert await send_text_message_instagram(
        db_session, channel=channel, message=msg, to_igsid="IGSID-OUT-42"
    )

    body = json.loads(route.calls.last.request.content)
    assert body["message"] == {
        "text": "¿Qué te interesa?",
        "quick_replies": [
            {"content_type": "text", "title": "Precios", "payload": "Precios"},
            {"content_type": "text", "title": "Horarios", "payload": "Horarios"},
        ],
    }


async def test_options_meta_would_refuse_are_refused_here(db_session) -> None:
    _channel, _inbox, conv, user = await seed_outbound(db_session, suffix="-qr-bad")

    async def create(content, options):
        return await create_message(
            db_session,
            conversation=conv,
            params=MessageBuilderParams(
                content=content,
                message_type="outgoing",
                content_attributes={"quick_replies": options},
                private=True,  # nothing goes to Meta
            ),
            user_id=user.id,
        )

    with pytest.raises(ChatwootHTTPException):
        await create("Hola", ["Una opción demasiado larga para Instagram"])
    with pytest.raises(ChatwootHTTPException):
        await create("Hola", [str(i) for i in range(14)])
    with pytest.raises(ChatwootHTTPException):
        await create("", ["Precios"])
    msg = await create("Hola", [" Precios ", "precios", "", "Horarios"])
    assert msg.content_attributes["quick_replies"] == ["Precios", "Horarios"]


async def test_the_tap_comes_back_with_its_payload(db_session) -> None:
    await seed_inbound(db_session, instagram_id="IG-QR", suffix="-qr-in")
    payload = _msg_payload(instagram_id="IG-QR", igsid="IGSID-QR", mid="ig.mid.tap", text="Precios")
    payload["entry"][0]["messaging"][0]["message"]["quick_reply"] = {"payload": "Precios"}

    out = await process_instagram_webhook(db_session, payload=payload)

    assert len(out) == 1
    assert out[0].content == "Precios"
    assert out[0].content_attributes["quick_reply"] == {"payload": "Precios"}
