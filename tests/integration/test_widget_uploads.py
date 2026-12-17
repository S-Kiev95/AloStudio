"""Integration tests for widget attachments.

  * ``POST /api/v1/widget/uploads`` — the visitor's file, through us, gated
    on the widget's ``attachments`` feature flag.
  * ``POST /api/v1/widget/messages`` accepts ``attachments`` so a
    visitor's uploaded file rides along on the message; only files of that
    upload (F22).
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.db import get_session
from app.core.storage import object_url
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.inboxes.models import WebWidget
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.web_widget import router as widget_router
from app.main import app

pytestmark = pytest.mark.integration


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


async def _seed_widget(db_session, *, suffix: str, attachments: bool = True):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@wu.example.com",
            account_name=f"WU{suffix}",
            user_full_name="WU Admin",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    result = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="Widget",
            channel_type="web_widget",
            channel_params={"website_url": "https://example.com"},
        ),
    ).perform()
    ww = result.channel
    assert isinstance(ww, WebWidget)
    if not attachments:
        ww.feature_flags = 0  # disables every widget feature, incl. attachments
        db_session.add(ww)
        await db_session.flush()
        await db_session.refresh(ww)
    return owner, result.inbox, ww


async def _token(client, ww: WebWidget) -> str:
    resp = await client.post(
        f"/api/v1/widget/config?website_token={ww.website_token}"
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["auth_token"]


@pytest.fixture
def store(monkeypatch) -> list[dict]:
    """The object store, without one."""
    kept: list[dict] = []

    async def _store(account_id, *, filename, content_type, data):
        kept.append({"content_type": content_type, "size": len(data)})
        key = f"accounts/{account_id}/uploads/{len(kept)}/{filename}"
        return {"key": key, "file_url": object_url(key)}

    monkeypatch.setattr(widget_router, "store_upload_blob", _store)
    return kept


async def _upload(client, ww: WebWidget, token: str, name: str, data: bytes = b"x", type_: str = ""):
    return await client.post(
        f"/api/v1/widget/uploads?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
        files={"file": (name, data, type_ or "application/octet-stream")},
    )


async def _send_files(client, ww: WebWidget, token: str, *files: dict):
    return await client.post(
        f"/api/v1/widget/messages?website_token={ww.website_token}",
        headers={"X-Auth-Token": token},
        json={"message": {"content": "mirá esta captura", "attachments": list(files)}},
    )


async def test_widget_upload_goes_with_the_message(client, db_session, store):
    _, _, ww = await _seed_widget(db_session, suffix="-on")
    token = await _token(client, ww)

    # The type is the extension's, not the one the browser claims.
    up = await _upload(client, ww, token, "foto.png", type_="text/html")
    assert up.status_code == 200, up.text
    assert store == [{"content_type": "image/png", "size": 1}]

    resp = await _send_files(client, ww, token, up.json())
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["content"] == "mirá esta captura"
    (att,) = body["attachments"]
    assert (att["file_type"], att["name"]) == ("image", "foto.png")
    # A link the visitor can open without a session, with nothing of ours.
    assert "/public/attachments/" in att["url"] and "sig=" in att["url"]


async def test_widget_upload_forbidden_when_disabled(client, db_session, store):
    _, _, ww = await _seed_widget(db_session, suffix="-off", attachments=False)
    token = await _token(client, ww)
    assert (await _upload(client, ww, token, "x.png")).status_code == 403
    assert store == []


@pytest.mark.parametrize("name", ["factura.exe", "foto.svg", "pagina.html", "sin-extension"])
async def test_widget_upload_refuses_other_types(client, db_session, store, name):
    _, _, ww = await _seed_widget(db_session, suffix="-type")
    token = await _token(client, ww)
    resp = await _upload(client, ww, token, name)
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "file_type"
    assert store == []


async def test_widget_upload_has_a_size_limit(client, db_session, store, monkeypatch):
    monkeypatch.setattr(widget_router, "FILE_MAX_BYTES", 10)
    _, _, ww = await _seed_widget(db_session, suffix="-size")
    token = await _token(client, ww)
    assert (await _upload(client, ww, token, "a.pdf", b"x" * 10)).status_code == 200
    resp = await _upload(client, ww, token, "a.pdf", b"x" * 11)
    assert resp.status_code == 413
    assert resp.json()["code"] == "file_too_large"


async def test_widget_message_takes_only_its_own_files(client, db_session):
    """The server and the team open what a message carries: never an address
    a stranger wrote, nor another account's file."""
    owner, _, ww = await _seed_widget(db_session, suffix="-msg")
    token = await _token(client, ww)
    account_id = owner.account.id
    for url in (
        "https://cdn.example.com/pic.png",
        "http://127.0.0.1:8000/health",
        object_url(f"accounts/{account_id + 1}/uploads/1/pic.png"),
        object_url(f"accounts/{account_id}/exports/1/datos.pdf"),
        object_url(f"accounts/{account_id}/uploads/1/pagina.html"),
    ):
        resp = await _send_files(client, ww, token, {"external_url": url})
        assert resp.status_code == 422, url
