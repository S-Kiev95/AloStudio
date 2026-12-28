"""A request over the limit gets a 413, wherever it was going."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core import middleware
from app.main import app

pytestmark = pytest.mark.unit


@pytest.fixture
async def client(monkeypatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setattr(middleware, "MAX_BODY_BYTES", 100)
    monkeypatch.setattr(middleware, "MAX_FORM_BYTES", 1000)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def _in_pieces(size: int) -> AsyncIterator[bytes]:
    for _ in range(size):
        yield b"x"


# One that FastAPI reads, and one that reads its own body.
@pytest.mark.parametrize("path", ["/auth/sign_in", "/webhooks/polar"])
async def test_a_body_over_the_limit_is_refused(client, path):
    headers = {"content-type": "application/json"}
    assert (await client.post(path, content=b"x" * 100, headers=headers)).status_code != 413
    for content in (b"x" * 101, _in_pieces(101)):  # with its length, and without
        resp = await client.post(path, content=content, headers=headers)
        assert resp.status_code == 413
        assert resp.json()["message"]


async def test_a_form_with_files_can_be_bigger(client):
    for size, refused in ((500, False), (1000, True)):
        resp = await client.post("/auth/sign_in", files={"file": ("a.png", b"x" * size)})
        assert (resp.status_code == 413) is refused
