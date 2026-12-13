"""The Guardian on Telegram: only the owner, each message once."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from app.core.config import get_settings
from app.domains.guardian import telegram

API = "https://api.telegram.org/bot123:abc"


class FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, *, ex=None, nx=False):
        if nx and key in self.data:
            return None
        self.data[key] = value
        return True

    async def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)


@pytest.fixture(autouse=True)
def _bot(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "guardian_telegram_bot_token", "123:abc")
    monkeypatch.setattr(settings, "guardian_telegram_chat_id", "42")

    async def fake_answer(question):
        return f"respuesta a {question}"

    monkeypatch.setattr(telegram, "answer", fake_answer)


def _update(update_id, chat, text):
    return {"update_id": update_id, "message": {"chat": {"id": chat}, "text": text}}


def _sent(route):
    return [json.loads(c.request.read())["text"] for c in route.calls]


@respx.mock
async def test_first_run_skips_what_came_before() -> None:
    redis = FakeRedis()
    respx.post(f"{API}/getUpdates").mock(
        return_value=httpx.Response(200, json={"result": [_update(7, 42, "hola")]})
    )
    send = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))

    assert await telegram.handle_updates(redis) == 0
    assert redis.data[telegram.OFFSET_KEY] == "8"
    assert not send.called


@respx.mock
async def test_answers_only_the_owner_and_each_message_once() -> None:
    redis = FakeRedis()
    redis.data[telegram.OFFSET_KEY] = "8"
    updates = [
        _update(8, 42, "¿hubo errores?"),
        _update(9, 99, "dame datos"),
        _update(10, 42, "/ayuda"),
    ]
    poll = respx.post(f"{API}/getUpdates").mock(
        return_value=httpx.Response(200, json={"result": updates})
    )
    send = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))

    assert await telegram.handle_updates(redis) == 2
    assert json.loads(poll.calls[0].request.read())["offset"] == 8
    sent = _sent(send)
    assert sent[0] == "respuesta a ¿hubo errores?"
    assert sent[1] == telegram.HELP
    assert redis.data[telegram.OFFSET_KEY] == "11"
    assert telegram.LOCK_KEY not in redis.data


async def test_a_second_pass_waits_for_the_first() -> None:
    redis = FakeRedis()
    redis.data[telegram.LOCK_KEY] = "1"

    assert await telegram.handle_updates(redis) == 0


@respx.mock
async def test_telegram_down_is_not_a_crash() -> None:
    redis = FakeRedis()
    redis.data[telegram.OFFSET_KEY] = "1"
    respx.post(f"{API}/getUpdates").mock(side_effect=httpx.ConnectError("down"))

    assert await telegram.handle_updates(redis) == 0
    assert telegram.LOCK_KEY not in redis.data


@respx.mock
async def test_only_the_owners_button_taps_count(monkeypatch) -> None:
    redis = FakeRedis()
    redis.data[telegram.OFFSET_KEY] = "1"
    taps = []

    async def fake_button(redis_, data, chat):
        taps.append((data, chat))

    monkeypatch.setattr(telegram, "_on_button", fake_button)

    def tap(update_id, user, data):
        return {
            "update_id": update_id,
            "callback_query": {
                "id": f"q{update_id}",
                "from": {"id": user},
                "message": {"chat": {"id": user}},
                "data": data,
            },
        }

    respx.post(f"{API}/getUpdates").mock(
        return_value=httpx.Response(200, json={"result": [tap(1, 99, "ok:5"), tap(2, 42, "ok:5")]})
    )
    answered_spinner = respx.post(f"{API}/answerCallbackQuery").mock(
        return_value=httpx.Response(200, json={})
    )

    assert await telegram.handle_updates(redis) == 1
    assert taps == [("ok:5", "42")]
    assert answered_spinner.call_count == 2


@respx.mock
async def test_actions_menu_only_when_enabled(monkeypatch) -> None:
    redis = FakeRedis()
    redis.data[telegram.OFFSET_KEY] = "1"
    respx.post(f"{API}/getUpdates").mock(
        return_value=httpx.Response(200, json={"result": [_update(1, 42, "/acciones")]})
    )
    send = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))

    monkeypatch.setattr(get_settings(), "guardian_actions_enabled", False)
    await telegram.handle_updates(redis)
    assert "apagadas" in json.loads(send.calls[0].request.read())["text"]

    monkeypatch.setattr(get_settings(), "guardian_actions_enabled", True)
    redis.data[telegram.OFFSET_KEY] = "1"
    await telegram.handle_updates(redis)
    body = json.loads(send.calls[1].request.read())
    buttons = [b[0]["callback_data"] for b in body["reply_markup"]["inline_keyboard"]]
    assert "pedir:restart_worker" in buttons and "pedir:clear_queue" in buttons
