"""The panel reports its errors to GlitchTip through ``/api/v1/client_errors``."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import client_errors
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.main import app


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


@pytest.fixture
async def headers(db_session) -> dict[str, str]:
    result = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="panel@rocket.example.com",
            account_name="Panel",
            user_full_name="Panel",
            user_password="Password123!",
            confirmed=True,
            locale="es",
        ),
    ).perform()
    headers, tokens = create_new_auth_token(user_tokens=result.user.tokens, uid=result.user.uid)
    result.user.tokens = tokens
    db_session.add(result.user)
    await db_session.flush()
    return headers.as_response_headers()


async def test_needs_a_signed_in_person(client) -> None:
    resp = await client.post("/api/v1/client_errors", json={"message": "boom"})
    assert resp.status_code == 401


async def test_forwards_each_report_until_the_minute_cap(client, headers, monkeypatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(client_errors, "forward", lambda report: sent.append(report.message))
    client_errors._recent.clear()
    for i in range(client_errors.PER_MINUTE + 3):
        resp = await client.post(
            "/api/v1/client_errors",
            json={"message": f"boom {i}", "path": "/accounts/1", "source": "boundary"},
            headers=headers,
        )
        assert resp.status_code == 204
    assert len(sent) == client_errors.PER_MINUTE


async def test_rejects_oversized_reports(client, headers) -> None:
    resp = await client.post("/api/v1/client_errors", json={"message": "x" * 5000}, headers=headers)
    assert resp.status_code == 422
