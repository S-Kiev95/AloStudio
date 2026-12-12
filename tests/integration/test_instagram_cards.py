"""Cards and carousels on Instagram (F21): a generic template."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from app.core.errors import ChatwootHTTPException
from app.domains.conversations.service import MessageBuilderParams, create_message
from tests.integration.test_instagram_outbound import _expected_url
from tests.integration.test_instagram_outbound import _seed as seed_outbound

pytestmark = pytest.mark.integration

CARDS = [
    {
        "title": "Técnico en Redes",
        "subtitle": "2 años, de noche",
        "image_url": "https://ctc.edu.uy/redes.jpg",
        "url": "https://ctc.edu.uy/redes",
        "buttons": [
            {"title": "Inscribirme", "url": "https://ctc.edu.uy/inscripcion"},
            {"title": "Más info"},
        ],
    },
    {"title": "Diseño Gráfico", "subtitle": "1 año"},
]


@respx.mock
async def test_the_text_then_the_carousel(db_session) -> None:
    _channel, _inbox, conv, user = await seed_outbound(db_session, suffix="-cards")
    route = respx.post(_expected_url(_channel)).mock(
        return_value=httpx.Response(200, json={"message_id": "ig.mid.cards"})
    )

    msg = await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(
            content="Estas son las carreras",
            message_type="outgoing",
            content_attributes={"instagram_cards": CARDS},
        ),
        user_id=user.id,
    )

    bodies = [json.loads(c.request.content)["message"] for c in route.calls]
    assert bodies[0] == {"text": "Estas son las carreras"}
    elements = bodies[1]["attachment"]["payload"]["elements"]
    assert bodies[1]["attachment"]["payload"]["template_type"] == "generic"
    assert elements[0] == {
        "title": "Técnico en Redes",
        "subtitle": "2 años, de noche",
        "image_url": "https://ctc.edu.uy/redes.jpg",
        "default_action": {"type": "web_url", "url": "https://ctc.edu.uy/redes"},
        "buttons": [
            {"type": "web_url", "title": "Inscribirme", "url": "https://ctc.edu.uy/inscripcion"},
            {"type": "postback", "title": "Más info", "payload": "Más info"},
        ],
    }
    assert elements[1] == {"title": "Diseño Gráfico", "subtitle": "1 año"}
    assert msg.source_id == "ig.mid.cards"


@respx.mock
async def test_cards_without_text_go_alone(db_session) -> None:
    _channel, _inbox, conv, user = await seed_outbound(db_session, suffix="-cards-alone")
    route = respx.post(_expected_url(_channel)).mock(
        return_value=httpx.Response(200, json={"message_id": "ig.mid.alone"})
    )

    await create_message(
        db_session,
        conversation=conv,
        params=MessageBuilderParams(
            content=None,
            message_type="outgoing",
            content_attributes={"instagram_cards": CARDS[1:]},
        ),
        user_id=user.id,
    )

    assert route.call_count == 1
    assert "attachment" in json.loads(route.calls[0].request.content)["message"]


async def test_cards_meta_would_refuse_are_refused_here(db_session) -> None:
    _channel, _inbox, conv, user = await seed_outbound(db_session, suffix="-cards-bad")

    async def create(cards):
        return await create_message(
            db_session,
            conversation=conv,
            params=MessageBuilderParams(
                content="x",
                message_type="outgoing",
                content_attributes={"instagram_cards": cards},
                private=True,
            ),
            user_id=user.id,
        )

    with pytest.raises(ChatwootHTTPException):
        await create([{"title": "Solo título"}])
    with pytest.raises(ChatwootHTTPException):
        await create([{"subtitle": "Sin título"}])
    with pytest.raises(ChatwootHTTPException):
        await create([{"title": "A", "subtitle": "b", "image_url": "ftp://x"}])
    with pytest.raises(ChatwootHTTPException):
        await create([{"title": str(i), "subtitle": "b"} for i in range(11)])
    with pytest.raises(ChatwootHTTPException):
        await create([{"title": "A", "buttons": [{"title": str(i)} for i in range(4)]}])
    msg = await create([{"title": " A ", "subtitle": "b", "buttons": []}, {"title": ""}])
    assert msg.content_attributes["instagram_cards"] == [{"title": "A", "subtitle": "b"}]
