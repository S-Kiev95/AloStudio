"""F20 — Instagram raffles: who takes part, the draw (every page of comments,
reproducible), and telling the winner once. Graph mocked with respx."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts import models as _contacts  # noqa: F401  (mapper)
from app.domains.conversations.models import Message
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.raffles import service as svc
from app.domains.raffles.models import InstagramRaffle, InstagramRaffleEntry
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.main import app

pytestmark = pytest.mark.integration

GRAPH = "https://graph.facebook.com/v23.0"
MEDIA = "17900000000000001"
NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
async def client(db_session, monkeypatch) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    async def _inline(raffle_id, started_at):
        await svc.run_draw(db_session, raffle_id, started_at)

    monkeypatch.setattr("app.workers.raffles.enqueue_draw", _inline)
    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


async def _seed(db_session, suffix: str):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@raffles.example.com",
            account_name=f"RAF{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="IG",
            channel_type="instagram",
            channel_params={"instagram_id": f"own{suffix}", "access_token": "PAGE-TOKEN"},
        ),
    ).perform()
    headers, tokens = create_new_auth_token(user_tokens=owner.user.tokens, uid=owner.user.uid)
    owner.user.tokens = tokens
    db_session.add(owner.user)
    await db_session.flush()
    return owner.account.id, result.inbox, result.channel, headers.as_response_headers()


async def _closed(db_session, account_id, channel, **extra) -> int:
    """A raffle that closed an hour ago."""
    values = {
        "account_id": account_id,
        "channel_instagram_id": channel.id,
        "ig_media_id": MEDIA,
        "owner_username": "mitienda",
        "title": "Navidad",
        "prize": "Un curso",
        "terms": "Bases",
        "closes_at": NOW - timedelta(hours=1),
        **extra,
    }
    raffle = InstagramRaffle(**values)
    db_session.add(raffle)
    await db_session.flush()
    assert raffle.id is not None
    return raffle.id


def _comment(cid: str, username: str | None, text: str = "participo", *, ago=2.0, **extra):
    at = NOW - timedelta(hours=ago)
    return {
        "id": cid,
        "text": text,
        "username": username,
        "timestamp": at.strftime("%Y-%m-%dT%H:%M:%S+0000"),
        **extra,
    }


def _comments(*items, following: str | None = None) -> httpx.Response:
    body: dict = {"data": list(items)}
    if following:
        body["paging"] = {"next": following}
    return httpx.Response(200, json=body)


def _body(inbox, **extra):
    return {
        "inbox_id": inbox.id,
        "ig_media_id": MEDIA,
        "title": "Navidad",
        "prize": "Un curso",
        "terms": "Instagram no lo patrocina.",
        "closes_at": (NOW + timedelta(days=3)).isoformat(),
        **extra,
    }


@respx.mock
async def test_create_and_pick_a_post(client, db_session):
    account, inbox, channel, headers = await _seed(db_session, "-new")
    post = {"id": MEDIA, "caption": "Sorteo", "permalink": "https://ig/p/1", "username": "mitienda"}
    respx.get(f"{GRAPH}/{MEDIA}").mock(return_value=httpx.Response(200, json=post))
    respx.get(f"{GRAPH}/{channel.instagram_id}/media").mock(
        return_value=httpx.Response(200, json={"data": [post]})
    )
    url = f"/api/v1/accounts/{account}/raffles"

    media = await client.get(f"{url}/media?inbox_id={inbox.id}", headers=headers)
    assert [m["id"] for m in media.json()["payload"]] == [MEDIA]

    created = await client.post(url, headers=headers, json=_body(inbox, keyword=" yo "))
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "open"
    assert created.json()["keyword"] == "yo"
    assert [r["title"] for r in (await client.get(url, headers=headers)).json()["payload"]] == [
        "Navidad"
    ]
    # Before the close there's nothing to draw.
    early = await client.post(f"{url}/{created.json()['id']}/draw", headers=headers)
    assert early.status_code == 422


@pytest.mark.parametrize(
    "bad",
    [
        {"closes_at": (NOW - timedelta(minutes=1)).isoformat()},
        {"closes_at": "2030-01-01T10:00:00"},
        {"winners": 0},
        {"terms": " "},
        {"ig_media_id": "1/../me"},
        {"inbox_id": 0},
    ],
)
async def test_create_refuses(client, db_session, bad):
    account, inbox, _, headers = await _seed(db_session, "-bad")
    r = await client.post(
        f"/api/v1/accounts/{account}/raffles", headers=headers, json=_body(inbox, **bad)
    )
    assert r.status_code == 422, r.text


@respx.mock
async def test_draw_reads_every_page_and_counts_each_person_once(client, db_session):
    account, _, channel, headers = await _seed(db_session, "-draw")
    raffle = await _closed(db_session, account, channel, keyword="Yo quiero")
    second = f"{GRAPH}/{MEDIA}/comments?after=B"
    respx.get(second).mock(
        return_value=_comments(_comment("6", "caro", "yo quiero!"), _comment("7", "dani", "lindo"))
    )
    respx.get(f"{GRAPH}/{MEDIA}/comments", params__contains={"access_token": "PAGE-TOKEN"}).mock(
        return_value=_comments(
            _comment("1", "ana", "YO QUIERO", ago=5),
            _comment("2", "Ana", "yo quiéro", ago=3),
            _comment(
                "3",
                "beto",
                "yo quiero",
                replies={"data": [_comment("3r", "eva", "yo quiero")]},
            ),
            _comment("4", "mitienda", "yo quiero"),
            _comment("5", "tarde", "yo quiero", ago=0.5),
            _comment("8", "oculto", "yo quiero", hidden=True),
            following=second,
        )
    )
    url = f"/api/v1/accounts/{account}/raffles/{raffle}"
    assert (await client.post(f"{url}/draw", headers=headers)).status_code == 200
    detail = (await client.get(url, headers=headers)).json()
    assert detail["status"] == "drawn"
    assert detail["entries"] == 3

    rows = (
        await db_session.exec(
            select(InstagramRaffleEntry)
            .where(InstagramRaffleEntry.raffle_id == raffle)
            .order_by(InstagramRaffleEntry.position)
        )
    ).all()
    assert {e.participant: e.ig_comment_id for e in rows} == {"ana": "2", "beto": "3", "caro": "6"}
    # Anyone with the list and the seed gets the same order.
    people = sorted(("ana", "beto", "caro"), key=lambda p: svc.ticket(detail["seed"], p))
    assert [e.participant for e in rows] == people
    assert [w["position"] for w in detail["current_winners"]] == [1]

    again = await client.post(f"{url}/draw", headers=headers)
    assert again.status_code == 422
    export = await client.get(f"{url}/export?format=csv", headers=headers)
    assert detail["seed"] in export.text


@respx.mock
async def test_a_page_that_fails_draws_nobody(client, db_session):
    account, _, channel, headers = await _seed(db_session, "-page")
    raffle = await _closed(db_session, account, channel)
    second = f"{GRAPH}/{MEDIA}/comments?after=B"
    respx.get(second).mock(return_value=httpx.Response(500, json={"error": {"message": "x"}}))
    respx.get(f"{GRAPH}/{MEDIA}/comments", params__contains={"access_token": "PAGE-TOKEN"}).mock(
        return_value=_comments(_comment("1", "ana"), following=second)
    )
    url = f"/api/v1/accounts/{account}/raffles/{raffle}"
    await client.post(f"{url}/draw", headers=headers)
    detail = (await client.get(url, headers=headers)).json()
    assert (detail["status"], detail["entries"]) == ("open", 0)
    assert detail["error"]


async def test_a_stale_attempt_cannot_finish_over_a_new_one(db_session):
    account, _, channel, _ = await _seed(db_session, "-stale")
    raffle_id = await _closed(
        db_session, account, channel, status="drawing", draw_started_at=NOW - timedelta(hours=1)
    )
    raffle = await svc.get_raffle(db_session, account, raffle_id, lock=True)
    old = raffle.draw_started_at
    await svc.start_draw(db_session, raffle)
    assert await svc.run_draw(db_session, raffle_id, old) is False
    with pytest.raises(Exception, match="haciendo"):
        await svc.start_draw(db_session, raffle)


async def _drawn(db_session, suffix, *, ago=2.0):
    account, _, channel, headers = await _seed(db_session, suffix)
    raffle = await _closed(
        db_session, account, channel, status="drawn", drawn_at=NOW, seed="0" * 64
    )
    ids = []
    for position, name in enumerate(("ana", "beto"), start=1):
        entry = InstagramRaffleEntry(
            account_id=account,
            raffle_id=raffle,
            position=position,
            participant=name,
            ticket="0" * 64,
            username=name,
            ig_comment_id=f"C{suffix}-{name}",
            text="yo",
            commented_at=NOW - timedelta(hours=ago),
        )
        db_session.add(entry)
        await db_session.flush()
        ids.append(entry.id)
    return f"/api/v1/accounts/{account}/raffles/{raffle}", headers, account, ids


@respx.mock
async def test_notify_once_and_retry_only_what_failed(client, db_session):
    url, headers, account, (ana, beto) = await _drawn(db_session, "-tell")
    reply = respx.post(f"{GRAPH}/C-tell-ana/replies").mock(
        return_value=httpx.Response(200, json={"id": "R1"})
    )
    private = respx.post(url__regex=r".*/me/messages.*").mock(
        side_effect=[
            httpx.Response(500, json={"error": {"message": "x"}}),
            httpx.Response(200, json={"recipient_id": "IGSID1", "message_id": "mid.1"}),
        ]
    )
    body = {"public_message": "¡Ganaste!", "private_message": "Pasá a buscarlo"}

    other = await client.post(f"{url}/entries/{beto}/notify", headers=headers, json=body)
    assert other.status_code == 422  # second place, not a winner

    first = (await client.post(f"{url}/entries/{ana}/notify", headers=headers, json=body)).json()
    assert first["failed"] == ["private"]
    second = (await client.post(f"{url}/entries/{ana}/notify", headers=headers, json=body)).json()
    assert second["failed"] == []
    third = (await client.post(f"{url}/entries/{ana}/notify", headers=headers, json=body)).json()
    assert third["current_winners"][0]["private_replied_at"]
    assert (reply.call_count, private.call_count) == (1, 2)
    sent = json.loads(private.calls[0].request.content)
    assert sent["recipient"] == {"comment_id": "C-tell-ana"}

    filed = (
        await db_session.exec(
            select(Message).where(Message.account_id == account, Message.source_id == "mid.1")
        )
    ).one()
    assert filed.content_attributes["automation"] == "instagram_raffle"

    gone = await client.post(
        f"{url}/entries/{ana}/discard", headers=headers, json={"reason": "menor"}
    )
    assert gone.status_code == 422  # already told


@respx.mock
async def test_private_message_past_seven_days_is_not_tried(client, db_session):
    url, headers, _, (ana, _) = await _drawn(db_session, "-late", ago=24 * 8)
    r = await client.post(
        f"{url}/entries/{ana}/notify", headers=headers, json={"private_message": "Hola"}
    )
    assert r.json()["failed"] == ["private_expired"]
    assert r.json()["current_winners"][0]["can_write_privately"] is False


async def test_discard_moves_to_the_next(client, db_session):
    url, headers, _, (ana, beto) = await _drawn(db_session, "-next")
    empty = await client.post(f"{url}/entries/{ana}/discard", headers=headers, json={"reason": " "})
    assert empty.status_code == 422
    r = (
        await client.post(
            f"{url}/entries/{ana}/discard", headers=headers, json={"reason": "Es menor"}
        )
    ).json()
    assert [w["id"] for w in r["current_winners"]] == [beto]
    assert r["discarded"][0]["discard_reason"] == "Es menor"


async def test_another_account_sees_nothing(client, db_session):
    url, _, _, _ = await _drawn(db_session, "-mine")
    other, _, _, headers = await _seed(db_session, "-other")
    raffle = url.rsplit("/", 1)[1]
    r = await client.get(f"/api/v1/accounts/{other}/raffles/{raffle}", headers=headers)
    assert r.status_code == 404
