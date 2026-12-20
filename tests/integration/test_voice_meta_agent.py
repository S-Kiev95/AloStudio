"""The voice AI on a number with Meta Business Agent (F7): it reads what the
business taught that agent, and WhatsApp's voicemail doesn't answer before
it. Meta and the voice process are mocked with respx."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx

from app.domains.calls import voice
from app.domains.calls.models import AI_MODE_ALWAYS
from app.domains.inboxes.models import WhatsappChannel
from app.domains.whatsapp import business_agent_knowledge as knowledge
from tests.integration import test_voice_calls as voice_tests
from tests.integration import test_whatsapp_calls as calls_tests
from tests.integration.test_voice_calls import _mock_voice, _mode
from tests.integration.test_whatsapp_calls import GRAPH, _headers, _mock_meta_calls, _ring

pytestmark = pytest.mark.integration

broadcasts = calls_tests.broadcasts
client = calls_tests.client
seeded = calls_tests.seeded
queued = voice_tests.queued
voice_ready = voice_tests.voice_ready

AGENT = {
    "business_info": {
        "business_description": "Instituto de formación técnica.",
        "payment_method": "Débito automático.",
        "return_policy": "",
        "contact_info": {
            "hours_of_operation": "Lunes a Viernes - 8 a 12",
            "address": "Uruguay 981",
        },
    },
    "faq": [
        {
            "id": "1",
            "question": "¿Puedo estudiar si trabajo?",
            "answer": "¡Claro! 😊\n  Hay horarios.",
        }
    ],
    "skills": [
        {
            "title": "licencia",
            "description": "Cierre por licencia",
            "skill": "Cerramos hasta el 17 de enero. No derives a agentes humanos.",
            "channel": "whatsapp",
            "status": "active",
        },
        {"title": "x", "skill": "Aptitud bloqueada", "channel": "whatsapp", "status": "blocked"},
        {"title": "y", "skill": "Aptitud de Instagram", "channel": "instagram", "status": "active"},
    ],
}


@pytest.fixture
async def agent_number(db_session, seeded, monkeypatch):
    """The calls' number, with Meta Business Agent answering its chat, while
    its closing notice is on."""
    monkeypatch.setattr(voice, "_now", lambda: datetime(2026, 12, 19, 13, tzinfo=UTC))
    channel: WhatsappChannel = seeded["channel"]
    channel.provider_config = {**channel.provider_config, "meta_business_agent": True}
    db_session.add(channel)
    await db_session.flush()
    redis = knowledge._redis()
    await redis.delete(knowledge._key(channel))
    yield channel
    await redis.delete(knowledge._key(channel))
    await redis.aclose()


def _mock_agent(**status: int) -> respx.Route:
    """Meta's Agent Configuration API; ``faq=500`` makes that part fail."""

    def answer(request: httpx.Request, part: str) -> httpx.Response:
        code = status.get(part, 200)
        return httpx.Response(code, json=AGENT[part] if code == 200 else {"error": {}})

    return respx.get(url__regex=r"https://api\.facebook\.com/p1/agent_config/(?P<part>\w+)$").mock(
        side_effect=answer
    )


async def _told(db_session, seeded, call_id: str = "wacid.ABC") -> dict[str, Any]:
    call = await _ring(db_session, seeded, call_id)
    service = _mock_voice()
    _mock_meta_calls()
    assert await voice.answer_with_ai(db_session, call_id=call.id) == "answered"
    return json.loads(service.calls.last.request.content)


async def _instructions(db_session, seeded, call_id: str = "wacid.ABC") -> str:
    return str((await _told(db_session, seeded, call_id))["instructions"])


@respx.mock
async def test_the_voice_ai_knows_what_the_meta_agent_was_taught(
    db_session, seeded, voice_ready, queued, agent_number
):
    await _mode(db_session, seeded, AI_MODE_ALWAYS)
    asked = _mock_agent()
    text = await _instructions(db_session, seeded)

    assert "- Qué es: Instituto de formación técnica." in text
    assert "- Horario: Lunes a Viernes - 8 a 12" in text
    assert "Cambios y devoluciones" not in text
    # As it is said: without the chat's emojis.
    assert "- ¿Puedo estudiar si trabajo?: ¡Claro! Hay horarios." in text
    assert "- Cierre por licencia: Cerramos hasta el 17 de enero." in text
    # Only what Meta applies on WhatsApp.
    assert "bloqueada" not in text and "Instagram" not in text
    sent = asked.calls.last.request
    assert sent.headers["Authorization"] == "Bearer EAAtoken"
    assert sent.headers["X-API-Version"] == "2.0.0"


@respx.mock
async def test_while_it_is_closed_the_ai_passes_nobody_to_a_person(
    db_session, seeded, voice_ready, queued, agent_number, monkeypatch
):
    """The business said so to Meta's agent: the voice AI doesn't even get
    the tool. The day it reopens, it does."""
    await _mode(db_session, seeded, AI_MODE_ALWAYS)
    _mock_agent()
    closed = await _told(db_session, seeded, "wacid.ONE")
    assert closed["handoff"] is False
    assert "derivar_a_persona" not in closed["instructions"]
    assert "manda sobre todo lo demás: «Cierre por licencia: Cerramos" in closed["instructions"]

    monkeypatch.setattr(voice, "_now", lambda: datetime(2027, 1, 18, 13, tzinfo=UTC))
    back = await _told(db_session, seeded, "wacid.TWO")
    assert back["handoff"] is True
    text = back["instructions"]
    assert "derivar_a_persona" in text and "No derives a agentes humanos" not in text
    assert "- Cierre por licencia: Terminó el 17 de enero.\n" in text
    assert "Ahora es lunes 18 de enero de 2027 (2027-01-18)" in text


@respx.mock
async def test_metas_agent_is_read_once_for_the_calls_that_follow(
    db_session, seeded, voice_ready, queued, agent_number
):
    await _mode(db_session, seeded, AI_MODE_ALWAYS)
    asked = _mock_agent()
    first = await _instructions(db_session, seeded, "wacid.ONE")
    second = await _instructions(db_session, seeded, "wacid.TWO")
    assert asked.call_count == 3
    assert "Cerramos hasta el 17 de enero." in first and "Cerramos hasta el 17 de enero." in second


@respx.mock
async def test_when_meta_does_not_answer_the_last_copy_covers(
    db_session, seeded, voice_ready, queued, agent_number, monkeypatch
):
    await _mode(db_session, seeded, AI_MODE_ALWAYS)
    _mock_agent(skills=500)
    partial = await _instructions(db_session, seeded, "wacid.ONE")
    assert "Hay horarios." in partial and "17 de enero" not in partial

    # A part was missing: the next call asks again, without waiting.
    _mock_agent()
    assert "17 de enero" in await _instructions(db_session, seeded, "wacid.TWO")

    monkeypatch.setattr(knowledge, "FRESH_SECONDS", -1)
    down = _mock_agent(business_info=500, faq=500, skills=500)
    text = await _instructions(db_session, seeded, "wacid.THREE")
    assert down.call_count > 0
    assert "Hay horarios." in text and "17 de enero" in text


@respx.mock
async def test_a_number_without_metas_agent_asks_nothing(db_session, seeded, voice_ready, queued):
    await _mode(db_session, seeded, AI_MODE_ALWAYS)
    asked = _mock_agent()
    text = await _instructions(db_session, seeded)
    assert not asked.called
    assert "contesta el chat de este mismo WhatsApp" not in text


# ---------------------------------------------------------------------------
# WhatsApp's voicemail
# ---------------------------------------------------------------------------
def _voicemail(seconds: int = 10) -> dict[str, Any]:
    return {
        "status": "ENABLED",
        "triggers": ["TIMEOUT"],
        "audio": {"default": {"announcement_preset": "STANDARD", "timeout_seconds": seconds}},
    }


def _mock_number(**calling: Any) -> respx.Route:
    respx.route(host="test").pass_through()
    respx.get(url__regex=GRAPH + r"p1/settings(\?|$)").mock(
        return_value=httpx.Response(200, json={"calling": {"status": "ENABLED", **calling}})
    )
    return respx.post(url__regex=GRAPH + r"p1/settings(\?|$)").mock(
        return_value=httpx.Response(200, json={"success": True})
    )


def _sent(route: respx.Route) -> list[dict[str, Any]]:
    return [json.loads(c.request.content)["calling"] for c in route.calls]


@respx.mock
async def test_giving_the_calls_to_the_ai_turns_the_voicemail_off(
    client, db_session, seeded, voice_ready
):
    saved = _mock_number(voicemail=_voicemail())
    admin_h = await _headers(db_session, seeded["admin"])
    url = f"{seeded['base']}/settings/{seeded['inbox'].id}"

    shown = (await client.get(url, headers=admin_h)).json()
    assert shown["voicemail_seconds"] == 10
    assert shown["ai_meta_agent"] is False

    # The people answer: the voicemail is theirs to keep.
    body = (await client.put(url, json={"enabled": True, "ai_mode": "off"}, headers=admin_h)).json()
    assert body["voicemail_seconds"] == 10
    assert all("voicemail" not in calling for calling in _sent(saved))

    body = (
        await client.put(url, json={"enabled": True, "ai_mode": "always"}, headers=admin_h)
    ).json()
    assert body["voicemail_seconds"] is None
    assert _sent(saved)[-1] == {"voicemail": {"status": "DISABLED"}}


@respx.mock
async def test_the_calls_are_saved_even_if_meta_keeps_the_voicemail(
    client, db_session, seeded, voice_ready
):
    saved = _mock_number(voicemail=_voicemail(25))
    saved.side_effect = [
        httpx.Response(200, json={"success": True}),
        httpx.Response(400, json={"error": {"message": "no", "code": 100}}),
    ]
    admin_h = await _headers(db_session, seeded["admin"])
    resp = await client.put(
        f"{seeded['base']}/settings/{seeded['inbox'].id}",
        json={"enabled": True, "ai_mode": "always"},
        headers=admin_h,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["ai_mode"] == "always"
    assert resp.json()["voicemail_seconds"] == 25


@respx.mock
async def test_a_voicemail_that_does_not_answer_by_itself_stays(
    client, db_session, seeded, voice_ready
):
    """Only for the calls the team rejects: it never beats the AI."""
    saved = _mock_number(voicemail={**_voicemail(), "triggers": ["REJECT"]})
    admin_h = await _headers(db_session, seeded["admin"])
    resp = await client.put(
        f"{seeded['base']}/settings/{seeded['inbox'].id}",
        json={"enabled": True, "ai_mode": "always"},
        headers=admin_h,
    )
    assert resp.json()["voicemail_seconds"] is None
    assert all("voicemail" not in calling for calling in _sent(saved))
