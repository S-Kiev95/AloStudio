"""Ice breakers and the persistent menu of an Instagram inbox (F21)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.core.db import get_session
from app.domains.instagram import connect_service as csvc
from app.domains.instagram.incoming import process_instagram_webhook
from app.main import app
from tests.integration.test_instagram_connect import (
    GRAPH,
    IG_GRAPH,
    _ig_channel,
    _seed,
)

pytestmark = pytest.mark.integration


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


async def _inbox(db_session, suffix: str, login_type: str):
    owner, headers = await _seed(db_session, suffix)
    inbox, channel = await _ig_channel(db_session, owner, suffix)
    await csvc.record_connection(
        db_session, channel_instagram_id=channel.id, login_type=login_type, connect_method="manual"
    )
    url = f"/api/v1/accounts/{owner.account.id}/inboxes/{inbox.id}/instagram_profile"
    return owner, headers, inbox, channel, url


@respx.mock
async def test_save_both_on_a_facebook_login_inbox(client, db_session) -> None:
    _o, headers, _i, _c, url = await _inbox(db_session, "-prof-fb", "facebook")
    route = respx.post(f"{GRAPH}/me/messenger_profile").mock(
        return_value=httpx.Response(200, json={"result": "success"})
    )

    resp = await client.put(
        url,
        headers=headers,
        json={
            "ice_breakers": [
                " ¿Qué carreras tienen? ",
                "¿qué carreras tienen?",
                "",
                "¿Cuánto sale?",
            ],
            "menu": [
                {"title": "Hablar con alguien"},
                {"title": "Ver la web", "url": "https://ctc.edu.uy"},
                {"title": ""},
            ],
        },
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "ice_breakers": ["¿Qué carreras tienen?", "¿Cuánto sale?"],
        "menu": [
            {"title": "Hablar con alguien", "url": ""},
            {"title": "Ver la web", "url": "https://ctc.edu.uy"},
        ],
    }
    request = route.calls[0].request
    assert request.url.params["platform"] == "instagram"
    assert request.url.params["access_token"] == "PAGE-TOKEN"
    body = json.loads(request.content)
    assert body["ice_breakers"][0]["call_to_actions"] == [
        {
            "question": "¿Qué carreras tienen?",
            "payload": "ib:ig-conn--prof-fb:¿Qué carreras tienen?",
        },
        {"question": "¿Cuánto sale?", "payload": "ib:ig-conn--prof-fb:¿Cuánto sale?"},
    ]
    assert body["persistent_menu"][0]["call_to_actions"] == [
        {
            "type": "postback",
            "title": "Hablar con alguien",
            "payload": "menu:ig-conn--prof-fb:Hablar con alguien",
        },
        {"type": "web_url", "title": "Ver la web", "url": "https://ctc.edu.uy"},
    ]


@respx.mock
async def test_an_empty_list_takes_it_away(client, db_session) -> None:
    _o, headers, _i, _c, url = await _inbox(db_session, "-prof-del", "instagram")
    post = respx.post(f"{IG_GRAPH}/me/messenger_profile").mock(
        return_value=httpx.Response(200, json={"success": True})
    )
    delete = respx.delete(f"{IG_GRAPH}/me/messenger_profile").mock(
        return_value=httpx.Response(200, json={"success": True})
    )

    resp = await client.put(url, headers=headers, json={"ice_breakers": ["Hola"], "menu": []})

    assert resp.status_code == 200, resp.text
    assert "platform" not in post.calls[0].request.url.params
    assert "persistent_menu" not in json.loads(post.calls[0].request.content)
    assert json.loads(delete.calls[0].request.content) == {"fields": ["persistent_menu"]}


@respx.mock
async def test_read_what_instagram_has(client, db_session) -> None:
    _o, headers, _i, _c, url = await _inbox(db_session, "-prof-get", "facebook")
    respx.get(f"{GRAPH}/me/messenger_profile").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {
                        "ice_breakers": [
                            {
                                "locale": "default",
                                "call_to_actions": [
                                    {"question": "¿Horarios?", "payload": "ib:¿Horarios?"}
                                ],
                            }
                        ],
                        "persistent_menu": [
                            {
                                "locale": "default",
                                "call_to_actions": [
                                    {"type": "web_url", "title": "Web", "url": "https://x.test"}
                                ],
                            }
                        ],
                    }
                ]
            },
        )
    )

    resp = await client.get(url, headers=headers)

    assert resp.json() == {
        "ice_breakers": ["¿Horarios?"],
        "menu": [{"title": "Web", "url": "https://x.test"}],
    }


@respx.mock
async def test_meta_refusing_says_why(client, db_session) -> None:
    _o, headers, _i, _c, url = await _inbox(db_session, "-prof-err", "facebook")
    respx.post(f"{GRAPH}/me/messenger_profile").mock(
        return_value=httpx.Response(400, json={"error": {"message": "Falta permiso"}})
    )

    resp = await client.put(
        url, headers=headers, json={"ice_breakers": ["Hola"], "menu": [{"title": "A"}]}
    )

    assert resp.status_code == 502
    assert "Falta permiso" in resp.text


async def test_wrong_input_and_other_accounts_are_refused(client, db_session) -> None:
    _o, headers, inbox, _c, url = await _inbox(db_session, "-prof-bad", "facebook")
    too_many = await client.put(url, headers=headers, json={"ice_breakers": list("abcde")})
    bad_link = await client.put(
        url, headers=headers, json={"menu": [{"title": "A", "url": "ftp://x"}]}
    )
    other, other_headers = await _seed(db_session, "-prof-other")
    foreign = await client.get(
        f"/api/v1/accounts/{other.account.id}/inboxes/{inbox.id}/instagram_profile",
        headers=other_headers,
    )

    assert too_many.status_code == 422 and bad_link.status_code == 422
    assert foreign.status_code == 404


def _tap(ig_id: str, mid: str, payload: str) -> dict:
    return {
        "object": "instagram",
        "entry": [
            {
                "id": ig_id,
                "time": 1700000000,
                "messaging": [
                    {
                        "sender": {"id": "IGSID-ICE"},
                        "recipient": {"id": ig_id},
                        "timestamp": 1700000001,
                        "postback": {"mid": mid, "title": "¿Horarios?", "payload": payload},
                    }
                ],
            }
        ],
    }


async def test_a_tap_on_an_ice_breaker_is_the_customers(db_session) -> None:
    from tests.integration.test_instagram_inbound import _seed as seed_inbound

    await seed_inbound(db_session, instagram_id="IG-ICE", suffix="-ice")

    out = await process_instagram_webhook(
        db_session, payload=_tap("IG-ICE", "ig.mid.ice", "ib:IG-ICE:¿Horarios?")
    )

    assert out[0].content == "¿Horarios?"
    assert out[0].message_type == 0
    assert out[0].content_attributes == {"postback": {"payload": "ib:IG-ICE:¿Horarios?"}}


async def test_a_tap_on_another_accounts_menu_is_our_own(db_session) -> None:
    """Both accounts are ours: Meta tells the tapping one too, and the
    menu it tapped belongs to the other."""
    from tests.integration.test_instagram_inbound import _seed as seed_inbound

    await seed_inbound(db_session, instagram_id="IG-TAPPER", suffix="-tapper")

    out = await process_instagram_webhook(
        db_session, payload=_tap("IG-TAPPER", "ig.mid.tapper", "menu:IG-OTHER:Hablar")
    )

    assert out[0].message_type == 1
    assert out[0].content_attributes == {"external_echo": True}
