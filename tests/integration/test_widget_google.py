"""A visitor of the website chat proves their email with Google (F22): the
state is for one chat and one browser, and the proof works once and only
there. Google is mocked with respx."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
import respx
from sqlmodel import select

from app.core.oauth_state import sign_oauth_state
from app.domains.contacts.models import Contact, ContactInbox
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams

from .test_auth_google import NONCE, _google_answers, google_config  # noqa: F401
from .test_web_chat import _url, chat, client  # noqa: F401

pytestmark = pytest.mark.integration


async def _state(client, widget) -> str:  # noqa: F811
    r = await client.get(_url("google/authorize_url", widget) + f"&nonce={NONCE}")
    assert r.status_code == 200, r.text
    query = parse_qs(urlparse(r.json()["url"]).query)
    # The panel's domain is for its users, not for their visitors.
    assert "hd" not in query
    assert query["redirect_uri"] == ["https://app.example.com/auth/google/callback"]
    return query["state"][0]


async def _proof(client, widget, **claims) -> str:  # noqa: F811
    state = await _state(client, widget)
    _google_answers(**{"hd": None, "email": "Ana@Example.com", "name": "Ana  Pérez", **claims})
    r = await client.post("/api/v1/widget/google", json={"code": "C", "state": state, "nonce": NONCE})
    assert r.status_code == 200, r.text
    return r.json()["proof"]


async def _enter(client, widget, proof, token=None):  # noqa: F811
    headers = {"X-Auth-Token": token} if token else {}
    return await client.post(_url("verification/google", widget), json={"proof": proof}, headers=headers)


@respx.mock
async def test_a_new_visitor_gets_a_record_with_their_name(client, chat, google_config, db_session):  # noqa: F811
    _, inbox, widget = chat
    proof = await _proof(client, widget)
    r = await _enter(client, widget, proof)
    assert r.status_code == 200, r.text
    contact = await db_session.get(Contact, r.json()["contact"]["id"])
    assert (contact.email, contact.name) == ("ana@example.com", "Ana Pérez")
    link = (
        await db_session.exec(select(ContactInbox).where(ContactInbox.contact_id == contact.id))
    ).one()
    assert link.inbox_id == inbox.id and link.hmac_verified

    # Once.
    assert (await _enter(client, widget, proof)).status_code == 422


@respx.mock
async def test_a_known_customer_keeps_their_record_and_name(client, chat, google_config, db_session):  # noqa: F811
    owner, _, widget = chat
    known = Contact(account_id=owner.account.id, name="Ana (mayorista)", email="ana@example.com")
    db_session.add(known)
    await db_session.flush()
    # They were writing without having said who they are.
    token = (await client.post(_url("config", widget), json={})).json()["auth_token"]
    r = await _enter(client, widget, await _proof(client, widget), token)
    assert r.json()["contact"]["id"] == known.id
    await db_session.refresh(known)
    assert known.name == "Ana (mayorista)"


@respx.mock
async def test_only_for_its_chat_and_its_browser(client, chat, google_config, db_session):  # noqa: F811
    owner, _, widget = chat
    other = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="Otra",
            channel_type="web_widget",
            channel_params={"website_url": "https://otra.example"},
        ),
    ).perform()
    assert (await _enter(client, other.channel, await _proof(client, widget))).status_code == 422

    state = await _state(client, widget)
    for body in (
        {"code": "C", "state": state, "nonce": "x" * 32},
        {"code": "C", "state": state},
        # The panel's sign-in is not a visitor's, nor the other way round.
        {"code": "C", "state": sign_oauth_state(0, flow=f"google_login:{NONCE}"), "nonce": NONCE},
        {"code": "C", "state": "x.y", "nonce": NONCE},
    ):
        assert (await client.post("/api/v1/widget/google", json=body)).status_code == 401
    r = await client.post("/auth/google", json={"code": "C", "state": state, "nonce": NONCE})
    assert r.status_code == 401


@respx.mock
async def test_an_address_google_did_not_verify_proves_nothing(client, chat, google_config):  # noqa: F811
    _, _, widget = chat
    state = await _state(client, widget)
    _google_answers(email="ana@example.com", email_verified=False)
    r = await client.post("/api/v1/widget/google", json={"code": "C", "state": state, "nonce": NONCE})
    assert r.status_code == 401


async def test_offered_only_when_it_is_set_up(client, chat, google_config):  # noqa: F811
    _, _, widget = chat
    assert (await client.get(_url("settings", widget))).json()["google"] is True
    google_config.google_client_secret = ""
    assert (await client.get(_url("settings", widget))).json()["google"] is False
    r = await client.get(_url("google/authorize_url", widget) + f"&nonce={NONCE}")
    assert r.status_code == 404
