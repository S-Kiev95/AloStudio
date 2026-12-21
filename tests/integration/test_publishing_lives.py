"""Live streams on YouTube: scheduling, the stream key, the chat read once for
everyone, ending and deleting. Google is mocked with respx."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text as sa_text
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.conversations import models as _conversations  # noqa: F401
from app.domains.publishing.models import LiveBroadcast, PublishingChannel
from app.domains.teams import models as _teams  # noqa: F401
from app.domains.users.models import AccountUser
from app.main import app

pytestmark = pytest.mark.integration

API = "https://www.googleapis.com/youtube/v3"
STREAM = {
    "id": "ST1",
    "cdn": {
        "ingestionInfo": {
            "ingestionAddress": "rtmp://a.example.com/live2",
            "rtmpsIngestionAddress": "rtmps://a.example.com/live2",
            "streamName": "clave-1234",
        }
    },
}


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


async def _seed(db_session, suffix: str):
    result = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@lives.example.com",
            account_name=f"Lives{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    return result.user, result.account


async def _headers(db_session, user) -> dict[str, str]:
    headers, user.tokens = create_new_auth_token(user_tokens=user.tokens, uid=user.uid)
    db_session.add(user)
    await db_session.flush()
    return headers.as_response_headers()


@pytest.fixture
async def world(db_session):
    user, account = await _seed(db_session, "1")
    channel = PublishingChannel(
        account_id=account.id,
        network="youtube",
        name="Canal CTC",
        external_id="UC123",
        credentials={
            "access_token": "YTTOKEN",
            "refresh_token": "YTREFRESH",
            "access_expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    db_session.add(channel)
    await db_session.flush()
    headers = await _headers(db_session, user)
    await db_session.commit()
    return account, channel, headers


def _payload(channel, **changes):
    return {
        "channel_id": channel.id,
        "title": "Charla abierta",
        "description": "Contamos las carreras",
        "scheduled_for": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        "privacy_status": "unlisted",
        **changes,
    }


def _mock_create() -> dict[str, respx.Route]:
    return {
        "event": respx.post(f"{API}/liveBroadcasts").mock(
            return_value=httpx.Response(200, json={"id": "LB1", "snippet": {}})
        ),
        "stream": respx.post(f"{API}/liveStreams").mock(
            return_value=httpx.Response(200, json=STREAM)
        ),
        "bind": respx.post(f"{API}/liveBroadcasts/bind").mock(
            return_value=httpx.Response(200, json={"id": "LB1"})
        ),
    }


def _mock_status(life_cycle: str, stream: str = "active") -> dict[str, respx.Route]:
    return {
        "event": respx.get(f"{API}/liveBroadcasts").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "LB1",
                            "snippet": {
                                "liveChatId": "CH1",
                                "actualStartTime": "2026-12-21T18:00:00Z",
                            },
                            "status": {"lifeCycleStatus": life_cycle},
                        }
                    ]
                },
            )
        ),
        "stream": respx.get(f"{API}/liveStreams").mock(
            return_value=httpx.Response(200, json={"items": [{"status": {"streamStatus": stream}}]})
        ),
    }


def _chat_page(*messages: tuple[str, str], token: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "nextPageToken": token,
            "pollingIntervalMillis": 5000,
            "items": [
                {
                    "id": id_,
                    "snippet": {
                        "displayMessage": text,
                        "publishedAt": "2026-12-21T18:01:00Z",
                    },
                    "authorDetails": {"displayName": "Ana", "isChatOwner": False},
                }
                for id_, text in messages
            ],
        },
    )


def _error(status: int, reason: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"errors": [{"reason": reason}]}})


async def _live(db_session, account, channel, **changes) -> LiveBroadcast:
    live = LiveBroadcast(
        **{
            "account_id": account.id,
            "channel_id": channel.id,
            "title": "Charla abierta",
            "scheduled_for": datetime.now(UTC) + timedelta(hours=1),
            "privacy_status": "unlisted",
            "external_id": "LB1",
            "stream_id": "ST1",
            "ingest": {"address": "rtmps://a.example.com/live2", "key": "clave-1234"},
            **changes,
        }
    )
    db_session.add(live)
    await db_session.commit()
    return live


@respx.mock
async def test_schedules_the_live_and_keeps_the_key_apart(client, db_session, world):
    account, channel, headers = world
    routes = _mock_create()
    base = f"/api/v1/accounts/{account.id}/lives"
    resp = await client.post(base, json=_payload(channel), headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["state"] == "scheduled"
    assert body["permalink"].endswith("LB1")
    assert "clave-1234" not in resp.text

    sent = json.loads(routes["event"].calls.last.request.content)
    assert sent["status"] == {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False}
    assert sent["contentDetails"]["enableAutoStart"] is True
    assert routes["bind"].calls.last.request.url.params["streamId"] == "ST1"

    key = await client.get(f"{base}/{body['id']}/stream_key", headers=headers)
    assert key.json() == {"address": "rtmps://a.example.com/live2", "key": "clave-1234"}
    assert key.headers["cache-control"] == "no-store"
    raw = (await db_session.exec(sa_text("SELECT ingest::text FROM live_broadcasts"))).one()[0]
    assert "clave-1234" not in raw


@respx.mock
async def test_a_failure_halfway_leaves_nothing_behind(client, db_session, world):
    account, channel, headers = world
    _mock_create()["stream"].mock(return_value=_error(403, "liveStreamingNotEnabled"))
    removed = respx.delete(f"{API}/liveBroadcasts").mock(return_value=httpx.Response(204))
    resp = await client.post(
        f"/api/v1/accounts/{account.id}/lives", json=_payload(channel), headers=headers
    )
    assert resp.status_code == 502
    assert "youtube.com/features" in resp.json()["message"]
    assert removed.calls.last.request.url.params["id"] == "LB1"
    assert (await db_session.exec(select(LiveBroadcast))).all() == []


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "  "},
        {"title": "a" * 101},
        {"title": "<b>"},
        {"privacy_status": "friends"},
        {"scheduled_for": "2020-01-01T00:00:00Z"},
        {"channel_id": 999999},
    ],
)
async def test_checks_before_calling_youtube(client, world, changes):
    account, channel, headers = world
    resp = await client.post(
        f"/api/v1/accounts/{account.id}/lives",
        json=_payload(channel, **changes),
        headers=headers,
    )
    assert resp.status_code == 422, resp.text


@respx.mock
async def test_the_chat_is_read_once_for_everyone(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel)
    status = _mock_status("live")
    chat = respx.get(f"{API}/liveChat/messages").mock(
        side_effect=[
            _chat_page(("M1", "Hola"), token="P2"),
            _chat_page(("M1", "Hola"), ("M2", "¿Hay becas?"), token="P3"),
        ]
    )
    url = f"/api/v1/accounts/{account.id}/lives/{live.id}"
    first = (await client.get(url, headers=headers)).json()
    assert first["state"] == "live"
    assert first["receiving"] is True
    assert [m["text"] for m in first["chat"]["messages"]] == ["Hola"]
    assert first["chat"]["open"] is True

    # A second viewer right after costs nothing.
    again = (await client.get(url, headers=headers)).json()
    assert again["chat"] == first["chat"]
    assert chat.call_count == 1
    assert status["event"].call_count == 1

    # Once it is old, only what is new is asked for, and nothing repeats.
    old = (datetime.now(UTC) - timedelta(seconds=20)).isoformat()
    live.chat = {**live.chat, "read_at": old}
    db_session.add(live)
    await db_session.commit()
    later = (await client.get(url, headers=headers)).json()
    assert [m["id"] for m in later["chat"]["messages"]] == ["M1", "M2"]
    assert chat.calls.last.request.url.params["pageToken"] == "P2"
    assert status["event"].call_count == 1


@respx.mock
async def test_a_chat_that_cannot_be_read_does_not_break_the_page(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel)
    _mock_status("live")
    chat = respx.get(f"{API}/liveChat/messages").mock(return_value=_error(403, "liveChatDisabled"))
    url = f"/api/v1/accounts/{account.id}/lives/{live.id}"
    resp = await client.get(url, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["problem"] == "Este vivo tiene el chat desactivado."
    assert resp.json()["chat"]["open"] is False
    await client.get(url, headers=headers)
    assert chat.call_count == 1


@respx.mock
async def test_writes_in_the_chat_as_the_channel(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel, state="live", chat_id="CH1")
    sent = respx.post(f"{API}/liveChat/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "M9",
                "snippet": {"displayMessage": "Sí, hay becas"},
                "authorDetails": {"displayName": "Canal CTC", "isChatOwner": True},
            },
        )
    )
    url = f"/api/v1/accounts/{account.id}/lives/{live.id}/chat"
    resp = await client.post(url, json={"text": " Sí, hay becas "}, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["messages"][-1]["from_channel"] is True
    body = json.loads(sent.calls.last.request.content)
    assert body["snippet"]["textMessageDetails"]["messageText"] == "Sí, hay becas"
    too_long = await client.post(url, json={"text": "a" * 201}, headers=headers)
    assert too_long.status_code == 422


@respx.mock
async def test_ends_the_live_even_if_it_had_just_ended(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel, state="live")
    respx.post(f"{API}/liveBroadcasts/transition").mock(
        return_value=_error(403, "redundantTransition")
    )
    url = f"/api/v1/accounts/{account.id}/lives/{live.id}"
    resp = await client.post(f"{url}/end", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["state"] == "ended"
    assert (await client.post(f"{url}/end", headers=headers)).status_code == 422


@respx.mock
async def test_changes_only_a_live_that_has_not_started(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel)
    put = respx.put(f"{API}/liveBroadcasts").mock(return_value=httpx.Response(200, json={}))
    url = f"/api/v1/accounts/{account.id}/lives/{live.id}"
    changes = _payload(channel, title="Otro título")
    resp = await client.patch(url, json=changes, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "Otro título"
    assert json.loads(put.calls.last.request.content)["id"] == "LB1"
    live.state = "live"
    db_session.add(live)
    await db_session.commit()
    assert (await client.patch(url, json=changes, headers=headers)).status_code == 422


@respx.mock
async def test_never_deletes_a_live_that_is_on_air(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel)
    _mock_status("live")
    respx.get(f"{API}/liveChat/messages").mock(return_value=_chat_page(token="P2"))
    resp = await client.delete(f"/api/v1/accounts/{account.id}/lives/{live.id}", headers=headers)
    assert resp.status_code == 422


@respx.mock
async def test_deleting_takes_it_off_youtube_only_before_it_starts(client, db_session, world):
    account, channel, headers = world
    live = await _live(db_session, account, channel)
    _mock_status("ready", stream="inactive")
    event = respx.delete(f"{API}/liveBroadcasts").mock(return_value=httpx.Response(204))
    stream = respx.delete(f"{API}/liveStreams").mock(return_value=httpx.Response(204))
    base = f"/api/v1/accounts/{account.id}/lives"
    assert (await client.delete(f"{base}/{live.id}", headers=headers)).status_code == 200
    assert (event.call_count, stream.call_count) == (1, 1)
    # The recording of one that ended stays on the channel.
    ended = await _live(db_session, account, channel, state="ended")
    assert (await client.delete(f"{base}/{ended.id}", headers=headers)).status_code == 200
    assert event.call_count == 1
    assert (await client.get(base, headers=headers)).json() == []


@respx.mock
async def test_a_live_deleted_on_youtube_shows_as_canceled(client, db_session, world):
    account, channel, headers = world
    await _live(db_session, account, channel)
    respx.get(f"{API}/liveBroadcasts").mock(return_value=httpx.Response(200, json={"items": []}))
    rows = (await client.get(f"/api/v1/accounts/{account.id}/lives", headers=headers)).json()
    assert [row["state"] for row in rows] == ["canceled"]


async def test_another_account_sees_nothing(client, db_session, world):
    account, channel, _ = world
    live = await _live(db_session, account, channel)
    other_user, other = await _seed(db_session, "2")
    headers = await _headers(db_session, other_user)
    await db_session.commit()
    base = f"/api/v1/accounts/{other.id}/lives"
    assert (await client.get(base, headers=headers)).json() == []
    for path in (f"{base}/{live.id}", f"{base}/{live.id}/stream_key"):
        assert (await client.get(path, headers=headers)).status_code == 404
    # Nor can it schedule on a channel that isn't its own.
    resp = await client.post(base, json=_payload(channel), headers=headers)
    assert resp.status_code == 422


@respx.mock
async def test_agents_see_the_live_but_not_the_key(client, db_session, world):
    account, channel, _ = world
    live = await _live(db_session, account, channel, state="ended")
    agent, _own = await _seed(db_session, "3")
    db_session.add(AccountUser(account_id=account.id, user_id=agent.id, role=0))
    headers = await _headers(db_session, agent)
    await db_session.commit()
    url = f"/api/v1/accounts/{account.id}/lives/{live.id}"
    assert (await client.get(url, headers=headers)).status_code == 200
    denied = await client.get(f"{url}/stream_key", headers=headers)
    assert denied.status_code in (401, 403)
    assert "clave-1234" not in denied.text
