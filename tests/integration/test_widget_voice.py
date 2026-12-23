"""Talking to the AI from the website's chat (F22, step 3): who can, for how
long, what stays in the conversation and what the visitor sees of it. The
voice process is mocked with respx."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.config import get_settings
from app.core.db import get_session
from app.domains.agent_bots.models import AGENT_BOT_TYPE_AI, AgentBot, AgentBotInbox
from app.domains.calls import voice as calls_voice
from app.domains.calls.models import (
    AI_MODE_ALWAYS,
    CALL_COMPLETED,
    CALL_FAILED,
    CALL_IN_PROGRESS,
    PROVIDER_WEB,
    Call,
    CallInboxSettings,
)
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations.listeners import wait_for_pending_broadcasts
from app.domains.conversations.models import (
    CONVERSATION_STATUS_OPEN,
    Conversation,
    Message,
)
from app.domains.usage.models import UsageRecord
from app.domains.web_widget.voice import seconds_offered
from app.main import app
from tests.integration import test_whatsapp_calls as calls_tests
from tests.integration.test_whatsapp_calls import _headers
from tests.integration.test_widget_conversations_router import _bootstrap_widget, _seed_widget

pytestmark = pytest.mark.integration

VOICE_URL = "http://voice.test"
broadcasts = calls_tests.broadcasts
OFFER = "v=0 the browser's offer"
ANSWER = "v=0 our answer"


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


@pytest.fixture
async def chat(client, db_session, monkeypatch):
    """A site's chat with a live AI that also talks, and a verified visitor."""
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "gm-test")
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    monkeypatch.setattr(settings, "voice_service_url", VOICE_URL)
    monkeypatch.setattr(settings, "voice_service_token", "vt-test")
    owner, inbox, ww = await _seed_widget(db_session)
    bot = AgentBot(
        account_id=owner.account.id,
        name="Sofi",
        bot_type=AGENT_BOT_TYPE_AI,
        bot_config={"instructions": "Vendemos cursos.", "mode": "live", "can_book": True},
    )
    db_session.add(bot)
    await db_session.flush()
    db_session.add(
        AgentBotInbox(account_id=owner.account.id, inbox_id=inbox.id, agent_bot_id=bot.id)
    )
    db_session.add(
        CallInboxSettings(inbox_id=inbox.id, account_id=owner.account.id, ai_mode=AI_MODE_ALWAYS)
    )
    await db_session.flush()
    token = await _bootstrap_widget(client, ww)
    visitor = (
        await db_session.exec(select(ContactInbox).where(ContactInbox.inbox_id == inbox.id))
    ).one()
    visitor.hmac_verified = True
    db_session.add(visitor)
    await db_session.flush()
    return {"owner": owner, "inbox": inbox, "ww": ww, "token": token, "visitor": visitor}


def _mock_voice(status: int = 200) -> respx.Route:
    respx.route(host="test").pass_through()
    respx.post(url__regex=rf"{VOICE_URL}/calls/.+/end").mock(return_value=httpx.Response(200, json={}))
    return respx.post(f"{VOICE_URL}/calls").mock(
        return_value=httpx.Response(status, json={"sdp_answer": ANSWER} if status == 200 else {})
    )


async def _post(client, chat, path: str, **body):
    return await client.post(
        f"/api/v1/widget/{path}?website_token={chat['ww'].website_token}",
        json=body,
        headers={"X-Auth-Token": chat["token"]},
    )


async def _calls(db_session, chat) -> list[Call]:
    rows = await db_session.exec(
        select(Call).where(Call.inbox_id == chat["inbox"].id).order_by(Call.id)
    )
    return list(rows.all())


async def _over(db_session, call: Call, seconds: int, *lines: tuple[str, str]) -> None:
    await calls_voice.ai_call_over(
        db_session,
        provider_call_id=call.provider_call_id,
        model="gemini-4-live",
        usage={"audio_seconds": seconds} if seconds else {},
        segments=[{"speaker": who, "text": text} for who, text in lines],
    )


@respx.mock
async def test_a_verified_visitor_talks_to_the_chats_ai(client, db_session, chat, monkeypatch):
    route = _mock_voice()
    runs: list[int] = []
    monkeypatch.setattr(
        "app.workers.ai_agent.enqueue_after_commit",
        lambda session, *, conversation_id, message_id: runs.append(message_id),
    )
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["sdp_answer"], body["seconds"]) == (ANSWER, 180)

    spec = json.loads(route.calls[0].request.content)
    assert (spec["web"], spec["max_seconds"], spec["sdp_offer"]) == (True, 180, OFFER)
    # What the chat's AI knows and may do, not something written twice.
    assert "Vendemos cursos." in spec["instructions"]
    assert "WhatsApp" not in spec["instructions"]
    assert "book_appointment" in json.dumps(spec["tools"])

    [call] = await _calls(db_session, chat)
    assert (call.provider, call.status, call.ai_answered) == (PROVIDER_WEB, CALL_IN_PROGRESS, True)
    assert call.message_id == body["message_id"]
    # Not also answered in writing.
    assert runs == []

    await _over(db_session, call, 42, ("customer", "¿Cuánto sale Excel?"), ("business", "Mil."))
    await db_session.refresh(call)
    assert (call.status, call.duration_seconds) == (CALL_COMPLETED, 42)
    spent = (await db_session.exec(select(UsageRecord))).one()
    assert spent.audio_seconds == 42
    message = await db_session.get(Message, call.message_id)
    assert "¿Cuánto sale Excel?" in message.content

    # The visitor sees that they talked, not what was written of it.
    seen = await client.get(
        f"/api/v1/widget/messages?website_token={chat['ww'].website_token}",
        headers={"X-Auth-Token": chat["token"]},
    )
    [shown] = [m for m in seen.json()["payload"] if m.get("call")]
    assert shown["call"] == {"status": "completed", "seconds": 42}
    assert shown["content"] == ""


@respx.mock
async def test_the_window_finds_out_that_the_ai_hung_up(client, db_session, chat, broadcasts):
    _mock_voice()
    await _post(client, chat, "calls", sdp=OFFER)
    [call] = await _calls(db_session, chat)
    await _over(db_session, call, 42)
    await db_session.commit()
    await wait_for_pending_broadcasts()
    told = [
        data["call"]
        for tokens, event, data in broadcasts.sent
        if event == "message.updated" and chat["visitor"].pubsub_token in tokens
    ]
    assert told[-1] == {"status": "completed", "seconds": 42}


@respx.mock
async def test_three_minutes_a_day_each(client, db_session, chat):
    route = _mock_voice()
    await _post(client, chat, "calls", sdp=OFFER)
    [first] = await _calls(db_session, chat)
    await _over(db_session, first, 100)

    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert resp.json()["seconds"] == 80
    assert json.loads(route.calls[1].request.content)["max_seconds"] == 80
    await _over(db_session, (await _calls(db_session, chat))[1], 70)

    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert resp.status_code == 429
    assert resp.json()["code"] == "no_minutes"
    assert route.call_count == 2


@respx.mock
async def test_a_call_knows_the_ai_money_left(client, db_session, chat):
    from app.domains.usage.limits import set_limit

    route = _mock_voice()
    account_id = chat["inbox"].account_id
    await set_limit(db_session, account_id, "ai", 0.04)  # not even a minute
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert (resp.status_code, resp.json()["code"]) == (409, "voice_off")
    await set_limit(db_session, account_id, "ai", 3)
    assert (await _post(client, chat, "calls", sdp=OFFER)).status_code == 200
    assert json.loads(route.calls[0].request.content)["max_usd"] == 3


@respx.mock
async def test_a_second_window_takes_over_the_call(client, db_session, chat):
    _mock_voice()
    await _post(client, chat, "calls", sdp=OFFER)
    await _post(client, chat, "calls", sdp=OFFER)
    first, second = await _calls(db_session, chat)
    assert (first.status, second.status) == (CALL_COMPLETED, CALL_IN_PROGRESS)

    assert (await _post(client, chat, "calls/end")).status_code == 200
    await db_session.refresh(second)
    assert second.status == CALL_COMPLETED


@respx.mock
async def test_who_cannot_talk(client, db_session, chat):
    route = _mock_voice()
    chat["visitor"].hmac_verified = False
    db_session.add(chat["visitor"])
    await db_session.flush()
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert (resp.status_code, resp.json()["code"]) == (403, "not_verified")

    chat["visitor"].hmac_verified = True
    db_session.add(chat["visitor"])
    row = await db_session.get(CallInboxSettings, chat["inbox"].id)
    row.ai_mode = "off"
    db_session.add(row)
    await db_session.flush()
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert (resp.status_code, resp.json()["code"]) == (409, "voice_off")

    row.ai_mode = AI_MODE_ALWAYS
    db_session.add(row)
    await _post(client, chat, "messages", message={"content": "hola"})
    conv = (await db_session.exec(select(Conversation))).one()
    conv.status = CONVERSATION_STATUS_OPEN
    db_session.add(conv)
    await db_session.flush()
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert (resp.status_code, resp.json()["code"]) == (409, "with_a_person")
    assert route.call_count == 0
    assert await _calls(db_session, chat) == []


@respx.mock
async def test_a_busy_voice_leaves_nothing_behind(client, db_session, chat):
    _mock_voice(503)
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert (resp.status_code, resp.json()["code"]) == (503, "voice_busy")
    assert await _calls(db_session, chat) == []
    assert (await db_session.exec(select(Conversation))).all() == []


@respx.mock
async def test_one_that_never_connects_costs_no_minutes(client, db_session, chat):
    _mock_voice()
    await _post(client, chat, "calls", sdp=OFFER)
    [call] = await _calls(db_session, chat)
    await _over(db_session, call, 0)
    await db_session.refresh(call)
    assert (call.status, call.duration_seconds) == (CALL_FAILED, 0)
    assert (await _post(client, chat, "calls", sdp=OFFER)).json()["seconds"] == 180


@respx.mock
async def test_the_handoff_goes_on_in_writing(client, db_session, chat):
    _mock_voice()
    await _post(client, chat, "calls", sdp=OFFER)
    [call] = await _calls(db_session, chat)
    assert await calls_voice.ai_handoff(
        db_session, provider_call_id=call.provider_call_id, reason="Un reclamo", summary="x"
    )
    assert not await calls_voice.transfer_plan(
        db_session, provider_call_id=call.provider_call_id, ai_down=True
    )
    assert "WhatsApp" not in calls_voice.handoff_words(False, web=True)
    conv = await db_session.get(Conversation, call.conversation_id)
    await db_session.refresh(conv)
    assert conv.status == CONVERSATION_STATUS_OPEN


@respx.mock
async def test_it_does_not_ask_again_for_the_verified_email(client, db_session, chat):
    contact = await db_session.get(Contact, chat["visitor"].contact_id)
    contact.name, contact.email = "Ana", "ana@example.com"
    db_session.add(contact)
    await db_session.flush()
    route = _mock_voice()
    await _post(client, chat, "calls", sdp=OFFER)
    told = json.loads(route.calls.last.request.content)["instructions"]
    assert "Ya verificó su email" in told and "puede estar mal" not in told
    assert "ana@example.com" not in told
    # What was heard doesn't become a note against the verified one.
    [call] = await _calls(db_session, chat)
    before = len((await db_session.exec(select(Message))).all())
    assert not await calls_voice.save_confirmed_email(
        db_session, provider_call_id=call.provider_call_id, email="bana@example.com"
    )
    assert len((await db_session.exec(select(Message))).all()) == before


async def test_the_window_knows_whether_it_can_offer_it(client, db_session, chat):
    url = f"/api/v1/widget/settings?website_token={chat['ww'].website_token}"
    assert (await client.get(url)).json()["voice_seconds"] == 180
    row = await db_session.get(CallInboxSettings, chat["inbox"].id)
    row.ai_mode = "off"
    db_session.add(row)
    await db_session.flush()
    assert (await client.get(url)).json()["voice_seconds"] == 0


async def test_an_admin_turns_it_on_and_picks_the_voice(client, db_session, chat):
    owner = chat["owner"]
    headers = await _headers(db_session, owner.user)
    url = f"/api/v1/accounts/{owner.account.id}/calls/web_settings/{chat['inbox'].id}"
    shown = (await client.get(url, headers=headers)).json()
    assert (shown["enabled"], shown["ai_answers"], shown["visitor_seconds"]) == (True, True, 180)
    resp = await client.put(url, headers=headers, json={"enabled": False, "ai_voice": "Kore"})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["enabled"], resp.json()["ai_voice"]) == (False, "Kore")
    resp = await client.put(url, headers=headers, json={"enabled": True, "ai_voice": "X"})
    assert resp.status_code == 422


@respx.mock
async def test_the_chat_has_minutes_a_day_for_all(client, db_session, chat):
    route = _mock_voice()
    row = await db_session.get(CallInboxSettings, chat["inbox"].id)
    row.daily_minutes = 2
    db_session.add(row)
    await db_session.flush()

    # What the chat has left, when it is less than what the visitor has.
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert resp.json()["seconds"] == 120
    [call] = await _calls(db_session, chat)
    # Under way it counts whole, so nobody else gets in.
    assert await seconds_offered(db_session, chat["inbox"]) == 0
    await _over(db_session, call, 60)
    assert await seconds_offered(db_session, chat["inbox"]) == 180

    await _post(client, chat, "calls", sdp=OFFER)
    await _over(db_session, (await _calls(db_session, chat))[1], 50)
    resp = await _post(client, chat, "calls", sdp=OFFER)
    assert (resp.status_code, resp.json()["code"]) == (409, "voice_off")
    assert route.call_count == 2


async def test_an_admin_limits_the_chats_day(client, db_session, chat):
    owner, inbox = chat["owner"], chat["inbox"]
    url = f"/api/v1/accounts/{owner.account.id}/calls/web_settings/{inbox.id}"
    headers = await _headers(db_session, owner.user)
    resp = await client.put(url, json={"enabled": True, "daily_minutes": 30}, headers=headers)
    assert resp.json()["daily_minutes"] == 30
    # Left out, it stays; null takes it away.
    resp = await client.put(url, json={"enabled": True}, headers=headers)
    assert resp.json()["daily_minutes"] == 30
    resp = await client.put(url, json={"enabled": True, "daily_minutes": None}, headers=headers)
    assert resp.json()["daily_minutes"] is None
    resp = await client.put(url, json={"enabled": True, "daily_minutes": 0}, headers=headers)
    assert resp.status_code == 422


@respx.mock
async def test_the_visitor_rates_the_call(client, db_session, chat):
    _mock_voice()
    started = (await _post(client, chat, "calls", sdp=OFFER)).json()
    message_id = started["message_id"]
    await _post(client, chat, "calls/end")

    assert (await _post(client, chat, "calls/rating", message_id=message_id, rating=4)).is_success
    said = await _post(
        client, chat, "calls/rating", message_id=message_id, rating=2, feedback=" No me entendió "
    )
    assert said.is_success
    # A later one without a comment doesn't lose it.
    await _post(client, chat, "calls/rating", message_id=message_id, rating=3)

    # The end of the call comes after, and keeps the rating.
    [call] = await _calls(db_session, chat)
    await _over(db_session, call, 40, ("customer", "Hola"))
    message = await db_session.get(Message, message_id)
    await db_session.refresh(message)
    assert message.content_attributes["call_rating"] == {"rating": 3, "feedback": "No me entendió"}
    assert message.content_attributes["data"]["duration"] == 40

    base = f"/api/v1/accounts/{chat['owner'].account.id}/csat_survey_responses"
    headers = await _headers(db_session, chat["owner"].user)
    [row] = (await client.get(base, headers=headers)).json()
    assert (row["rating"], row["feedback_message"]) == (3, "No me entendió")
    assert row["voice_call"] is True and "assigned_agent" not in row
    numbers = (await client.get(f"{base}/metrics", headers=headers)).json()
    assert (numbers["total_count"], numbers["total_sent_messages_count"]) == (1, 1)


@respx.mock
async def test_only_their_own_call_and_from_1_to_5(client, db_session, chat):
    _mock_voice()
    message_id = (await _post(client, chat, "calls", sdp=OFFER)).json()["message_id"]
    for rating in (0, 6):
        bad = await _post(client, chat, "calls/rating", message_id=message_id, rating=rating)
        assert bad.status_code == 422
    other = {**chat, "token": await _bootstrap_widget(client, chat["ww"])}
    theirs = await _post(client, other, "calls/rating", message_id=message_id, rating=1)
    assert theirs.status_code == 404
