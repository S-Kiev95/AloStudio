"""The voice AI passing a call to a person, live (F7).

The customer stays connected to the voice process (WhatsApp has no
"transfer"); the call rings again for the inbox with the process's offer,
and the agent who answers is joined to the customer there, never at Meta.
The audio bridge itself is tested in ``tests/unit/test_voice_bridge.py``;
here, what the API and the database do around it. Meta and the voice
process are mocked with respx.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
import respx

from app.core.i18n import DEFAULT_LOCALE, t
from app.domains.calls import voice
from app.domains.calls.models import AI_MODE_ALWAYS, Call
from app.domains.conversations.models import Conversation
from app.domains.conversations.service import wait_for_pending_sends
from tests.integration import test_voice_calls as voice_tests
from tests.integration.test_voice_calls import VOICE_URL, _answered, _mode
from tests.integration.test_whatsapp_calls import (
    ANSWER,
    _headers,
    _meta_settings_mocks,
    _mock_meta_calls,
    _mock_meta_text,
    _replies,
)

pytestmark = pytest.mark.integration

# The calls and voice tests' fixtures.
broadcasts = voice_tests.broadcasts
client = voice_tests.client
seeded = voice_tests.seeded
voice_ready = voice_tests.voice_ready
queued = voice_tests.queued

HOLD_OFFER = "v=0\r\no=- 77 2 IN IP4 203.0.113.7\r\ns=-\r\nt=0 0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"


async def _on_hold(db_session, seeded) -> Call:
    """A call the AI answered and is passing on: the customer on hold."""
    call = await _answered(db_session, seeded)
    await _mode(db_session, seeded, AI_MODE_ALWAYS, ai_transfer=True)
    assert await voice.transfer_waiting(db_session, provider_call_id="wacid.ABC", offer=HOLD_OFFER)
    await db_session.refresh(call)
    return call


def _voice_joins(status: int = 200) -> respx.Route:
    return respx.post(f"{VOICE_URL}/calls/wacid.ABC/agent").mock(
        return_value=httpx.Response(status, json={"ok": True} if status == 200 else {})
    )


async def _take(client, db_session, seeded, call: Call) -> None:
    agent_h = await _headers(db_session, seeded["agent"])
    for step in ("pre_accept", "accept"):
        resp = await client.post(
            f"{seeded['base']}/{call.id}/{step}", json={"sdp": ANSWER}, headers=agent_h
        )
        assert resp.status_code == 200, resp.text


@respx.mock
async def test_the_inbox_decides_whether_the_ai_passes_calls_live(
    client, db_session, seeded, voice_ready
):
    respx.route(host="test").pass_through()
    _meta_settings_mocks()
    admin_h = await _headers(db_session, seeded["admin"])
    url = f"{seeded['base']}/settings/{seeded['inbox'].id}"
    assert (await client.get(url, headers=admin_h)).json()["ai_transfer"] is False

    resp = await client.put(
        url, json={"enabled": True, "ai_mode": "always", "ai_transfer": True}, headers=admin_h
    )
    assert resp.status_code == 200, resp.text
    assert (await client.get(url, headers=admin_h)).json()["ai_transfer"] is True


async def test_the_ai_passes_it_live_only_when_wanted_and_open(
    db_session, seeded, voice_ready, queued, monkeypatch
):
    await _answered(db_session, seeded)
    # Off by default: the AI only leaves it for a person to call back.
    assert not await voice.transfer_plan(db_session, provider_call_id="wacid.ABC")
    assert voice.handoff_words(False) == t(DEFAULT_LOCALE, "calls.ai.transfer_later")

    await _mode(db_session, seeded, AI_MODE_ALWAYS, ai_transfer=True)
    assert await voice.transfer_plan(db_session, provider_call_id="wacid.ABC")
    assert voice.handoff_words(True) == t(DEFAULT_LOCALE, "calls.ai.transfer_live")

    async def closed(*_args: Any) -> bool:
        return False

    monkeypatch.setattr(voice, "_inside_hours", closed)
    assert not await voice.transfer_plan(db_session, provider_call_id="wacid.ABC")


async def test_a_call_the_ai_cannot_go_on_with_goes_to_the_team_if_it_is_open(
    db_session, seeded, voice_ready, queued, monkeypatch
):
    call = await _answered(db_session, seeded)
    assert await voice.answered(db_session, provider_call_id="wacid.ABC")
    # Even with live passing off: there is no AI left to go on.
    assert await voice.transfer_plan(db_session, provider_call_id="wacid.ABC", ai_down=True)

    async def closed(*_args: Any) -> bool:
        return False

    monkeypatch.setattr(voice, "_inside_hours", closed)
    assert not await voice.transfer_plan(
        db_session, provider_call_id="wacid.ABC", ai_down=True
    )
    call.status = "connecting"
    db_session.add(call)
    await db_session.flush()
    assert not await voice.answered(db_session, provider_call_id="wacid.ABC")


async def test_the_customer_on_hold_rings_for_the_inbox(
    db_session, seeded, voice_ready, queued, broadcasts
):
    from app.domains.calls import service as calls_service

    call = await _on_hold(db_session, seeded)
    assert (call.status, call.ai_answered, call.answered_by_id) == ("ringing", True, None)
    assert call.sdp_offer == HOLD_OFFER
    assert call.transferred_at is not None

    shown = await calls_service.present_call(db_session, call)
    assert shown["transferred"] is True
    assert shown["can_answer"] is True
    assert seeded["agent"].id in shown["ring_user_ids"]
    rang = [data for _, event, data in broadcasts.sent if event == "call.updated"]
    assert rang[-1]["call"]["status"] == "ringing"
    assert rang[-1]["call"]["transferred"] is True


@respx.mock
async def test_an_agent_takes_it_at_the_voice_process_not_at_meta(
    client, db_session, seeded, voice_ready, queued
):
    respx.route(host="test").pass_through()
    call = await _on_hold(db_session, seeded)
    ai_answered_at = call.answered_at
    meta = _mock_meta_calls()
    joined = _voice_joins()
    agent_h = await _headers(db_session, seeded["agent"])

    shown = (await client.get(f"{seeded['base']}/{call.id}", headers=agent_h)).json()
    assert shown["sdp_offer"] == HOLD_OFFER

    await _take(client, db_session, seeded, call)
    assert json.loads(joined.calls.last.request.content) == {"sdp": ANSWER}
    assert not meta.called

    await db_session.refresh(call)
    assert (call.status, call.answered_by_id) == ("in_progress", seeded["agent"].id)
    # The call started when the AI answered it.
    assert call.answered_at == ai_answered_at


@respx.mock
async def test_when_the_voice_process_cannot_join_them_it_rings_again(
    client, db_session, seeded, voice_ready, queued
):
    respx.route(host="test").pass_through()
    call = await _on_hold(db_session, seeded)
    _voice_joins(500)
    agent_h = await _headers(db_session, seeded["agent"])

    resp = await client.post(
        f"{seeded['base']}/{call.id}/pre_accept", json={"sdp": ANSWER}, headers=agent_h
    )
    assert resp.status_code == 502
    await db_session.refresh(call)
    # Still the AI's, still ringing for the others.
    assert (call.status, call.ai_answered, call.answered_by_id) == ("ringing", True, None)


@respx.mock
async def test_an_agent_who_cannot_connect_leaves_it_for_the_next(
    client, db_session, seeded, voice_ready, queued
):
    respx.route(host="test").pass_through()
    call = await _on_hold(db_session, seeded)
    held_at = call.transferred_at
    next_offer = HOLD_OFFER.replace("77", "78")
    joins = respx.post(f"{VOICE_URL}/calls/wacid.ABC/agent").mock(
        side_effect=[
            httpx.Response(200, json={"ok": False, "sdp_offer": next_offer}),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    admin_h = await _headers(db_session, seeded["admin"])
    resp = await client.post(
        f"{seeded['base']}/{call.id}/pre_accept", json={"sdp": ANSWER}, headers=admin_h
    )
    assert (resp.status_code, resp.json()["code"]) == (502, "calls.voice_unavailable")
    await db_session.refresh(call)
    assert (call.status, call.ai_answered, call.answered_by_id) == ("ringing", True, None)
    assert call.transferred_at > held_at

    agent_h = await _headers(db_session, seeded["agent"])
    shown = (await client.get(f"{seeded['base']}/{call.id}", headers=agent_h)).json()
    assert shown["sdp_offer"] == next_offer
    await _take(client, db_session, seeded, call)
    assert joins.call_count == 2
    await db_session.refresh(call)
    assert (call.status, call.answered_by_id) == ("in_progress", seeded["agent"].id)


async def test_a_call_the_ai_had_for_long_rings_as_long_as_any_other(
    db_session, seeded, voice_ready, queued
):
    from app.domains.calls import service as calls_service

    call = await _on_hold(db_session, seeded)
    call.created_at -= timedelta(minutes=10)
    db_session.add(call)
    await db_session.flush()

    async def ringing() -> list[int | None]:
        rows = await calls_service.active_calls(
            db_session, account_id=seeded["account"].id, user_id=seeded["agent"].id
        )
        return [row.id for row in rows]

    assert await ringing() == [call.id]
    assert await calls_service.expire_stale(db_session) == 0
    call.transferred_at -= timedelta(minutes=10)
    db_session.add(call)
    await db_session.flush()
    assert await ringing() == []


async def test_nobody_picks_up_and_the_customer_hears_we_call_back(
    db_session, seeded, voice_ready, queued
):
    call = await _on_hold(db_session, seeded)
    await _mode(db_session, seeded, AI_MODE_ALWAYS, missed_call_reply=True)
    with respx.mock:
        meta = _mock_meta_calls()
        texted = _mock_meta_text()
        await voice.transfer_unanswered(db_session, provider_call_id="wacid.ABC")
        assert json.loads(meta.calls.last.request.content)["action"] == "terminate"
        assert not texted.called  # once it is saved
        await db_session.commit()
        await wait_for_pending_sends(db_session)
        assert texted.called
    await db_session.refresh(call)
    assert (call.status, call.end_reason) == ("missed", "transfer_unanswered")
    assert len(await _replies(db_session, call.conversation_id)) == 1
    conversation = await db_session.get(Conversation, call.conversation_id)
    assert t(DEFAULT_LOCALE, "calls.missed.label") in (conversation.cached_label_list or "")


@respx.mock
async def test_the_agent_hangs_up_and_both_sides_end(
    client, db_session, seeded, voice_ready, queued
):
    respx.route(host="test").pass_through()
    call = await _on_hold(db_session, seeded)
    _voice_joins()
    await _take(client, db_session, seeded, call)

    meta = _mock_meta_calls()
    dropped = respx.post(f"{VOICE_URL}/calls/wacid.ABC/end").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    agent_h = await _headers(db_session, seeded["agent"])
    resp = await client.post(f"{seeded['base']}/{call.id}/hangup", headers=agent_h)
    assert resp.status_code == 200, resp.text
    assert json.loads(meta.calls.last.request.content)["action"] == "terminate"
    assert dropped.called
    await db_session.refresh(call)
    assert call.status == "completed"


@respx.mock
async def test_when_the_customer_leaves_a_live_call_it_completes(
    client, db_session, seeded, voice_ready, queued
):
    respx.route(host="test").pass_through()
    call = await _on_hold(db_session, seeded)
    _voice_joins()
    await _take(client, db_session, seeded, call)

    meta = _mock_meta_calls()
    await voice.transfer_over(db_session, provider_call_id="wacid.ABC", customer_left=True)
    assert not meta.called  # Meta's side is already gone
    await db_session.refresh(call)
    assert call.status == "completed"


async def test_a_call_that_never_reached_a_person_ends_unanswered(
    db_session, seeded, voice_ready, queued
):
    call = await _on_hold(db_session, seeded)
    with respx.mock:
        _mock_meta_calls()
        await voice.transfer_over(db_session, provider_call_id="wacid.ABC")
    await db_session.refresh(call)
    assert (call.status, call.end_reason) == ("missed", "transfer_unanswered")
