"""AloStudio forms inside Instagram, as a link (F21, step 4)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.db import get_session
from app.domains.contacts.models import Contact
from app.domains.conversations.models import Conversation, Message
from app.domains.forms.models import WhatsappForm, WhatsappFormResponse
from app.domains.instagram import web_form
from app.main import app
from tests.integration.test_instagram_reactions import _headers, _thread
from tests.integration.test_whatsapp_forms import QUESTIONS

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


async def _setup(client, db_session, suffix: str):
    _s, hello = await _thread(db_session, f"IG-F{suffix}", suffix)
    conv = await db_session.get(Conversation, hello.conversation_id)
    headers = await _headers(db_session, conv.account_id)
    created = await client.post(
        f"/api/v1/accounts/{conv.account_id}/forms",
        headers=headers,
        json={
            "title": "Inscripción 2027",
            "message": "Completá tus datos para inscribirte.",
            "cta": "Inscribirme",
            "questions": QUESTIONS,
        },
    )
    assert created.status_code == 200, created.text
    form = await db_session.get(WhatsappForm, created.json()["id"])
    return conv, headers, form


@respx.mock
async def test_the_form_goes_as_a_link_and_comes_back_as_an_answer(client, db_session) -> None:
    respx.post(url__regex=r"https://graph\.(facebook|instagram)\.com/.*/messages").mock(
        return_value=httpx.Response(200, json={"message_id": "ig.mid.out"})
    )
    conv, headers, form = await _setup(client, db_session, "-f1")

    sent = await client.post(
        f"/api/v1/accounts/{conv.account_id}/conversations/{conv.display_id}/instagram/form",
        headers=headers,
        json={"form_id": form.id},
    )
    assert sent.status_code == 200, sent.text
    button = sent.json()["content_attributes"]["instagram_buttons"][0]
    assert button["title"] == "Inscribirme"
    token = button["url"].rsplit("/f/", 1)[1]
    assert web_form.parse(token) == (conv.id, form.id)

    shown = await client.get(f"/public/forms/{token}")
    assert shown.status_code == 200
    assert shown.json()["title"] == "Inscripción 2027"
    assert [q["type"] for q in shown.json()["questions"]] == ["text", "choice", "multi", "email"]
    assert "account" not in str(shown.json())

    keys = [q["key"] for q in form.questions]
    done = await client.post(
        f"/public/forms/{token}",
        json={"answers": {keys[0]: "Ana", keys[1]: 1, keys[2]: [0, 2], keys[3]: "ana@example.com"}},
    )
    assert done.status_code == 200, done.text

    msg = (
        await db_session.exec(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.message_type == 0)
            .order_by(Message.id.desc())  # type: ignore[union-attr]
        )
    ).first()
    assert msg.content.startswith("Inscripción 2027\nNombre: Ana\n")
    assert msg.content_attributes["form_response"]["answers"][keys[2]] == ["Mañana", "Noche"]
    response = (
        await db_session.exec(
            select(WhatsappFormResponse).where(WhatsappFormResponse.form_id == form.id)
        )
    ).one()
    assert response.conversation_id == conv.id
    contact = await db_session.get(Contact, conv.contact_id)
    assert contact.custom_attributes["curso"] == "Inglés"


@respx.mock
async def test_a_bad_link_or_a_missing_answer_is_refused(client, db_session) -> None:
    conv, _, form = await _setup(client, db_session, "-f2")
    token = web_form.token_for(conv.id, form.id)
    forged = token[:-1] + ("1" if token.endswith("0") else "0")

    assert (await client.get(f"/public/forms/{forged}")).status_code == 404
    assert (
        await client.get(f"/public/forms/{conv.id + 1}.{form.id}.{token[-32:]}")
    ).status_code == 404
    keys = [q["key"] for q in form.questions]
    missing = await client.post(f"/public/forms/{token}", json={"answers": {keys[1]: 0}})
    assert missing.status_code == 422
    assert "Nombre" in missing.json()["message"]


async def test_only_instagram_conversations_send_it_this_way(client, db_session) -> None:
    from tests.integration.test_whatsapp_forms import _seed as seed_whatsapp

    owner, _inbox, _channel, conv, _contact, headers = await seed_whatsapp(db_session, "-f3")
    created = await client.post(
        f"/api/v1/accounts/{owner.account.id}/forms",
        headers=headers,
        json={"title": "T", "message": "M", "cta": "Abrir", "questions": QUESTIONS},
    )
    resp = await client.post(
        f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}/instagram/form",
        headers=headers,
        json={"form_id": created.json()["id"]},
    )
    assert resp.status_code == 422
