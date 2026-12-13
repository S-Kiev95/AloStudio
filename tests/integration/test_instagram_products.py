"""Catalogue products in an Instagram chat (F21, step 10)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.core.db import get_session
from app.domains.conversations.models import Conversation
from app.domains.integrations.models import IntegrationsHook
from app.domains.products.models import Product
from app.main import app
from tests.integration.test_instagram_reactions import _headers, _thread

pytestmark = pytest.mark.integration

SEND = r"https://graph\.(facebook|instagram)\.com/.*/me/messages.*"
CATALOG = r"https://graph\.facebook\.com/.*/777/products.*"
AVAILABLE = r"https://graph\.(facebook|instagram)\.com/.*/available_catalogs.*"
NO_PERMISSION = httpx.Response(400, json={"error": {"code": 10, "message": "no permission"}})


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


async def _setup(db_session, suffix: str, *, linked: bool | None = True):
    _s, hello = await _thread(db_session, f"IG-P{suffix}", suffix)
    conv = await db_session.get(Conversation, hello.conversation_id)
    db_session.add(
        IntegrationsHook(
            account_id=conv.account_id,
            app_id="meta_catalog",
            hook_type=0,
            status=1,
            settings={
                "catalog_id": "777",
                **({"instagram_links": {f"IG-P{suffix}": linked}} if linked is not None else {}),
            },
            reference_id="777",
            access_token="cat-token",
        )
    )
    products = []
    for i, name in enumerate(("Excel", "Inglés")):
        p = Product(
            account_id=conv.account_id,
            name=name,
            description="Curso",
            price=Decimal("1200"),
            currency="UYU",
            url="https://ctc.example/c",
            image_url="https://ctc.example/c.png",
            meta_sync=True,
            meta_retailer_id=f"alo{suffix}-{i}",
            meta_synced_at=datetime.now(UTC),
        )
        db_session.add(p)
        products.append(p)
    await db_session.flush()
    return conv, products, await _headers(db_session, conv.account_id)


@respx.mock
async def test_products_go_as_metas_product_template(client, db_session) -> None:
    conv, products, headers = await _setup(db_session, "-p1")
    respx.get(url__regex=AVAILABLE).mock(return_value=NO_PERMISSION)
    respx.get(url__regex=CATALOG).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": "9001", "retailer_id": "alo-p1-0"},
                    {"id": "9002", "retailer_id": "alo-p1-1"},
                ]
            },
        )
    )
    sent = respx.post(url__regex=SEND).mock(
        return_value=httpx.Response(200, json={"message_id": "m"})
    )

    resp = await client.post(
        f"/api/v1/accounts/{conv.account_id}/conversations/{conv.display_id}/instagram/products",
        headers=headers,
        json={"product_ids": [p.id for p in products], "body": "Mirá estos cursos"},
    )

    assert resp.status_code == 200, resp.text
    spec = resp.json()["content_attributes"]["instagram_products"]
    assert [i["meta_id"] for i in spec["items"]] == ["9001", "9002"]
    bodies = [json.loads(c.request.content) for c in sent.calls]
    assert bodies[0]["message"] == {"text": "Mirá estos cursos"}
    assert bodies[1]["message"]["attachment"]["payload"] == {
        "template_type": "product",
        "elements": [{"id": "9001"}, {"id": "9002"}],
    }
    assert len(bodies) == 2  # the summary in ``content`` is not sent


@respx.mock
async def test_a_product_meta_does_not_have_yet_is_named(client, db_session) -> None:
    conv, products, headers = await _setup(db_session, "-p2")
    respx.get(url__regex=AVAILABLE).mock(return_value=NO_PERMISSION)
    respx.get(url__regex=CATALOG).mock(
        return_value=httpx.Response(200, json={"data": [{"id": "9001", "retailer_id": "alo-p2-0"}]})
    )

    resp = await client.post(
        f"/api/v1/accounts/{conv.account_id}/conversations/{conv.display_id}/instagram/products",
        headers=headers,
        json={"product_ids": [p.id for p in products]},
    )

    assert resp.status_code == 422
    assert "Inglés" in resp.json()["message"]


def test_metas_invalid_product_error_says_what_to_connect() -> None:
    from app.domains.instagram.graph import meta_error_text

    resp = httpx.Response(
        400,
        json={
            "error": {
                "message": "(#100) Identificador de producto no válido",
                "code": 100,
                "error_subcode": 2018320,
            }
        },
    )
    assert "conectado a la cuenta de Instagram" in meta_error_text(resp)


def _base(conv) -> str:
    return f"/api/v1/accounts/{conv.account_id}/conversations/{conv.display_id}/instagram/products"


async def _links(db_session, account_id: int) -> dict:
    from app.domains.crm.meta_catalog import get_link

    hook = await get_link(db_session, account_id)
    await db_session.refresh(hook)
    return dict((hook.settings or {}).get("instagram_links") or {})


@respx.mock
async def test_no_products_until_someone_says_the_catalogue_is_connected(
    client, db_session
) -> None:
    conv, _products, headers = await _setup(db_session, "-p3", linked=None)
    respx.get(url__regex=AVAILABLE).mock(return_value=NO_PERMISSION)

    before = (await client.get(_base(conv), headers=headers)).json()
    sent = await client.post(_base(conv), headers=headers, json={"product_ids": [_products[0].id]})
    after = (await client.post(f"{_base(conv)}/linked", headers=headers)).json()

    assert before["linked"] is None and before["products"] == []
    assert sent.status_code == 422
    assert after["linked"] is True and len(after["products"]) == 2


@respx.mock
async def test_meta_says_which_catalogues_the_account_has_when_it_can(client, db_session) -> None:
    conv, _products, headers = await _setup(db_session, "-p4", linked=None)
    respx.get(url__regex=AVAILABLE).mock(
        return_value=httpx.Response(200, json={"data": [{"catalog_id": "555"}]})
    )

    out = (await client.get(_base(conv), headers=headers)).json()

    assert out["linked"] is False and out["products"] == []
    assert await _links(db_session, conv.account_id) == {"IG-P-p4": False}


@respx.mock
async def test_meta_refusing_the_products_as_not_on_the_account_unlinks_it(
    client, db_session
) -> None:
    conv, products, headers = await _setup(db_session, "-p5")
    respx.get(url__regex=AVAILABLE).mock(return_value=NO_PERMISSION)
    respx.get(url__regex=CATALOG).mock(
        return_value=httpx.Response(200, json={"data": [{"id": "9001", "retailer_id": "alo-p5-0"}]})
    )
    respx.post(url__regex=SEND).mock(
        return_value=httpx.Response(
            400, json={"error": {"code": 100, "error_subcode": 2018320, "message": "(#100) x"}}
        )
    )

    resp = await client.post(_base(conv), headers=headers, json={"product_ids": [products[0].id]})

    assert resp.status_code == 200
    assert await _links(db_session, conv.account_id) == {"IG-P-p5": False}
    assert (await client.get(_base(conv), headers=headers)).json()["products"] == []
