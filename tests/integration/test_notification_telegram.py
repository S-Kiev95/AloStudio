"""Integration tests for the notices on each person's Telegram.

* ``/notification_settings/telegram`` — the link that connects it, for one use.
* ``read_messages`` — the worker hears the ``/start`` of whoever opened theirs.
* ``send_notification_telegram`` — only what they picked, to their chat.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import pytest
import respx
from arq import Retry
from httpx import ASGITransport, AsyncClient

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.crm.activities import remind_due_activities, save_activity
from app.domains.notifications import mailer, push, telegram
from app.domains.notifications.models import (
    NOTIFICATION_TYPE_COMPLAINT_CREATED,
    NOTIFICATION_TYPE_CONVERSATION_MENTION,
)
from app.domains.notifications.service import create_notification, get_or_create_settings
from app.main import app
from app.workers import scheduler

pytestmark = pytest.mark.integration

API = "https://api.telegram.org/bot123:abc"


@pytest.fixture(autouse=True)
def _bot(monkeypatch):
    monkeypatch.setattr(get_settings(), "notices_telegram_bot_token", "123:abc")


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


async def _seed_user(db_session, suffix: str):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"me{suffix}@telegram.example.com",
            account_name=f"Telegram{suffix}",
            user_full_name=f"Me{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    headers, new_tokens = create_new_auth_token(user_tokens=owner.user.tokens, uid=owner.user.uid)
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    url = f"/api/v1/accounts/{owner.account.id}/notification_settings"
    return owner, headers.as_response_headers(), url


def _wrote(text: str, *, chat: int = 42, kind: str = "private", language: str = "es"):
    """What Telegram hands over when ``chat`` writes ``text`` to the bot."""
    return httpx.Response(
        200,
        json={
            "result": [
                {
                    "update_id": 7,
                    "message": {
                        "chat": {"id": chat, "type": kind},
                        "from": {"language_code": language},
                        "text": text,
                    },
                }
            ]
        },
    )


_NOTHING = httpx.Response(200, json={"result": []})


def _sent(route) -> list[dict]:
    return [json.loads(call.request.read()) for call in route.calls]


@respx.mock
async def test_the_link_connects_once_and_can_be_undone(client, db_session, monkeypatch):
    _, headers, url = await _seed_user(db_session, "-link")
    respx.post(f"{API}/getMe").respond(json={"result": {"username": "avisos_bot"}})
    poll = respx.post(f"{API}/getUpdates")
    send = respx.post(f"{API}/sendMessage").respond(json={"result": {}})

    before = (await client.get(url, headers=headers)).json()
    assert before["telegram_available"] is True and before["telegram_connected"] is False

    res = await client.post(f"{url}/telegram", headers=headers)
    assert res.status_code == 200, res.text
    link, _, code = res.json()["url"].partition("?start=")
    assert link == "https://t.me/avisos_bot" and code

    poll.side_effect = [_wrote(f"/start {code}"), _NOTHING]
    await telegram.read_messages(db_session)

    # The second call is what tells Telegram that message was read.
    assert _sent(poll)[1]["offset"] == 8
    assert _sent(send)[0]["chat_id"] == "42"
    assert "Listo" in _sent(send)[0]["text"]
    after = (await client.get(url, headers=headers)).json()
    assert after["telegram_connected"] is True
    # It starts with the ones they already had for the app.
    assert after["selected_telegram_flags"] == after["selected_push_flags"] != []

    # The same link in someone else's hands: it no longer connects anybody.
    poll.side_effect = [_wrote(f"/start {code}", chat=99, language="en-US"), _NOTHING]
    await telegram.read_messages(db_session)
    assert _sent(send)[1]["chat_id"] == "99"
    assert "Each link works once" in _sent(send)[1]["text"]

    res = await client.patch(
        url, headers=headers, json={"selected_telegram_flags": ["complaint_created"]}
    )
    assert res.json()["telegram_connected"] is True

    # An installation left without the bot doesn't show it as connected.
    with monkeypatch.context() as without:
        without.setattr(get_settings(), "notices_telegram_bot_token", "")
        gone = (await client.get(url, headers=headers)).json()
        assert gone["telegram_available"] is gone["telegram_connected"] is False

    res = await client.delete(f"{url}/telegram", headers=headers)
    assert res.json()["telegram_connected"] is False
    # What they picked stays for the next time.
    assert res.json()["selected_telegram_flags"] == ["complaint_created"]


@respx.mock
async def test_only_a_start_in_a_private_chat_is_heard(client, db_session):
    _, headers, url = await _seed_user(db_session, "-group")
    respx.post(f"{API}/getMe").respond(json={"result": {"username": "avisos_bot"}})
    poll = respx.post(f"{API}/getUpdates")
    send = respx.post(f"{API}/sendMessage").respond(json={"result": {}})
    code = (await client.post(f"{url}/telegram", headers=headers)).json()["url"].split("=")[1]

    for wrote in (_wrote(f"/start {code}", kind="group"), _wrote("hola")):
        poll.side_effect = [wrote, _NOTHING]
        await telegram.read_messages(db_session)

    assert not send.called
    assert (await client.get(url, headers=headers)).json()["telegram_connected"] is False


@respx.mock
async def test_a_bot_that_does_not_answer_gives_no_link(client, db_session):
    _, headers, url = await _seed_user(db_session, "-down")
    respx.post(f"{API}/getMe").respond(401, json={"ok": False})

    assert (await client.post(f"{url}/telegram", headers=headers)).status_code == 422


async def _complaint(db_session, suffix: str, **picked):
    """A notice for someone with Telegram connected."""
    owner, _, _ = await _seed_user(db_session, suffix)
    setting = await get_or_create_settings(
        db_session, account_id=owner.account.id, user_id=owner.user.id
    )
    setting.telegram_chat_id = "42"
    setting.telegram_subscriptions = ["complaint_created"]
    db_session.add(setting)
    notification = await create_notification(
        db_session,
        account_id=owner.account.id,
        user_id=owner.user.id,
        notification_type=picked.get("notification_type", NOTIFICATION_TYPE_COMPLAINT_CREATED),
        primary_actor_type="Complaint",
        primary_actor_id=5,
        meta={"title": "R-5 Llegó roto"},
    )
    return setting, notification


async def test_what_the_scheduler_announces_goes_out_every_way(db_session, monkeypatch):
    """Not only the chats' notices: a task that fell due, for one."""
    owner, _, _ = await _seed_user(db_session, "-due")
    past = datetime(2026, 1, 1, tzinfo=UTC).isoformat()
    await save_activity(
        db_session,
        account_id=owner.account.id,
        activity=None,
        payload={"title": "Llamar", "due_at": past, "owner_id": owner.user.id},
    )
    ways: set[str] = set()
    for way, module in (("email", mailer), ("push", push), ("telegram", telegram)):

        async def _queue(notification_id: int, way: str = way) -> None:
            ways.add(way)

        monkeypatch.setattr(module, f"enqueue_notification_{way}", _queue)

    await scheduler._notify(db_session, remind_due_activities)

    assert ways == {"email", "push", "telegram"}


@respx.mock
async def test_sends_what_they_picked_with_its_link(db_session):
    setting, notification = await _complaint(db_session, "-send")
    send = respx.post(f"{API}/sendMessage").respond(json={"result": {}})

    assert await telegram.send_notification_telegram(db_session, notification_id=notification.id)

    title, body, link = _sent(send)[0]["text"].split("\n")
    assert title and body == "R-5 Llegó roto"
    assert link.endswith(f"/accounts/{setting.account_id}/complaints/5")
    assert _sent(send)[0]["chat_id"] == "42"


@respx.mock
async def test_the_ones_they_left_out_are_not_sent(db_session):
    _, notification = await _complaint(
        db_session, "-out", notification_type=NOTIFICATION_TYPE_CONVERSATION_MENTION
    )
    send = respx.post(f"{API}/sendMessage").respond(json={"result": {}})

    assert not await telegram.send_notification_telegram(
        db_session, notification_id=notification.id
    )
    assert not send.called


@respx.mock
async def test_who_blocked_the_bot_is_not_connected_any_more(db_session):
    setting, notification = await _complaint(db_session, "-blocked")
    respx.post(f"{API}/sendMessage").respond(
        403, json={"description": "Forbidden: bot was blocked by the user"}
    )

    assert not await telegram.send_notification_telegram(
        db_session, notification_id=notification.id
    )
    assert setting.telegram_chat_id is None


@respx.mock
async def test_too_many_at_once_go_on_when_telegram_says(db_session):
    setting, notification = await _complaint(db_session, "-many")
    respx.post(f"{API}/sendMessage").respond(429, json={"parameters": {"retry_after": 8}})

    with pytest.raises(Retry) as waits:
        await telegram.send_notification_telegram(db_session, notification_id=notification.id)
    assert waits.value.defer_score == 8000
    assert setting.telegram_chat_id == "42"
