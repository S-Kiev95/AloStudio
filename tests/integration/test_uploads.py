"""Integration tests for attachment uploads.

Two layers:
  * ``test_upload_endpoint_*`` — the ``POST /uploads`` surface returns a
    well-formed pre-signed PUT URL namespaced under the account.
  * ``test_presigned_put_roundtrip_live`` — the *definitive* check: a real
    PUT to MinIO with the signed URL. A 200 there proves the SigV4
    signature is correct (MinIO answers 403 SignatureDoesNotMatch on a bad
    one). Skips when MinIO isn't reachable so the suite stays green without
    it.
"""

from __future__ import annotations

import io
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock
from uuid import uuid4

import av
import httpx
import numpy as np
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.storage import object_url, presigned_put_url
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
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


async def _seeded(db_session):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="admin@up.example.com",
            account_name="Up Inc",
            user_full_name="Up Admin",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    headers, new_tokens = create_new_auth_token(
        user_tokens=owner.user.tokens, uid=owner.user.uid
    )
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    return owner, headers.as_response_headers()


async def test_upload_endpoint_returns_presigned_url(client, db_session):
    owner, hdrs = await _seeded(db_session)
    acc = owner.account.id

    resp = await client.post(
        f"/api/v1/accounts/{acc}/uploads",
        json={"filename": "my report.pdf", "content_type": "application/pdf"},
        headers=hdrs,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # Key is namespaced under the account + carries the sanitised filename.
    assert body["key"].startswith(f"accounts/{acc}/uploads/")
    assert body["key"].endswith("my-report.pdf")
    # The upload URL is a SigV4 pre-signed URL.
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in body["upload_url"]
    assert "X-Amz-Signature=" in body["upload_url"]
    assert body["expires_in"] == 900
    assert body["file_url"] == object_url(body["key"])


async def test_upload_endpoint_requires_auth(client, db_session):
    owner, _ = await _seeded(db_session)
    resp = await client.post(
        f"/api/v1/accounts/{owner.account.id}/uploads",
        json={"filename": "x.png"},
    )
    assert resp.status_code == 401, resp.text


@respx.mock
async def test_only_its_account_sees_a_file(client, db_session):
    owner, hdrs = await _seeded(db_session)
    acc = owner.account.id
    photo = object_url(f"accounts/{acc}/uploads/1/foto.png")
    respx.get(url__startswith=photo).mock(
        side_effect=[httpx.Response(200, content=b"png"), httpx.Response(404)]
    )

    async def see(url: str, headers: dict[str, str] = hdrs) -> httpx.Response:
        return await client.get(
            f"/api/v1/accounts/{acc}/uploads/blob", params={"url": url}, headers=headers
        )

    seen = await see(photo)
    assert (seen.status_code, seen.content) == (200, b"png"), seen.text
    assert seen.headers["content-type"] == "image/png"
    assert (await see(photo)).status_code == 404  # no longer there
    assert (await see(photo, {})).status_code == 401
    # Another account's, and an address that isn't of our store.
    for url in (object_url(f"accounts/{acc + 1}/uploads/1/foto.png"), "http://127.0.0.1:8000/health"):
        assert (await see(url)).status_code == 404


async def test_presigned_put_roundtrip_live():
    """PUT a real object to MinIO with a signed URL — proves the signature."""
    settings = get_settings()
    endpoint = settings.s3_endpoint_url.rstrip("/")

    # Skip cleanly when MinIO isn't up (keeps the suite green without it).
    try:
        async with httpx.AsyncClient(timeout=3.0) as probe:
            health = await probe.get(f"{endpoint}/minio/health/live")
        if health.status_code >= 500:
            pytest.skip("MinIO not healthy")
    except (httpx.HTTPError, OSError):
        pytest.skip("MinIO not reachable")

    async with httpx.AsyncClient(timeout=10.0) as http:
        # Ensure the bucket exists (idempotent — 200 created / 409 exists).
        bucket_resp = await http.put(presigned_put_url(""))
        assert bucket_resp.status_code in (200, 409), bucket_resp.text

        key = f"test-uploads/{uuid4().hex}.txt"
        put_resp = await http.put(
            presigned_put_url(key), content=b"hola desde el test"
        )
        assert put_resp.status_code == 200, put_resp.text


async def test_a_file_over_the_limit_is_refused(client, db_session, monkeypatch):
    owner, hdrs = await _seeded(db_session)
    stored = AsyncMock()
    monkeypatch.setattr("app.domains.uploads.router.store_upload_blob", stored)
    monkeypatch.setattr("app.domains.uploads.router.MAX_UPLOAD_BYTES", 100)
    monkeypatch.setattr("app.domains.uploads.service.MAX_IMAGE_BYTES", 100)
    for kind in ("blob", "instagram_media", "email_asset"):
        resp = await client.post(
            f"/api/v1/accounts/{owner.account.id}/uploads/{kind}",
            headers=hdrs,
            files={"file": ("foto.png", b"x" * 101, "image/png")},
        )
        assert resp.status_code == 422, kind
        assert "MB" in resp.json()["message"]
    stored.assert_not_called()


def _recording(container: str, codec: str, seconds: int = 2) -> bytes:
    """A tone, as a browser records it."""
    out = io.BytesIO()
    with av.open(out, mode="w", format=container) as target:
        stream = target.add_stream(codec, rate=48_000, layout="mono")
        tone = np.sin(np.arange(48_000 * seconds) * 2 * np.pi * 440 / 48_000)
        frame = av.AudioFrame.from_ndarray(
            (tone * 8_000).astype(np.int16).reshape(1, -1), format="s16", layout="mono"
        )
        frame.sample_rate = 48_000
        target.mux(stream.encode(frame))
        target.mux(stream.encode(None))
    return out.getvalue()


@pytest.mark.parametrize("recorded", [("webm", "libopus"), ("ogg", "libopus"), ("mp4", "aac")])
@pytest.mark.parametrize("extension", ["ogg", "m4a"])
async def test_a_recording_becomes_what_the_channel_takes(
    client, db_session, monkeypatch, recorded, extension
):
    owner, hdrs = await _seeded(db_session)
    stored = AsyncMock(return_value={"key": "k", "file_url": "http://store/k"})
    monkeypatch.setattr("app.domains.uploads.router.store_upload_blob", stored)
    url = f"/api/v1/accounts/{owner.account.id}/uploads/voice_note"
    files = {"file": ("nota", _recording(*recorded), "audio/webm")}
    resp = await client.post(url, headers=hdrs, files=files, data={"extension": extension})
    assert resp.status_code == 200, resp.text
    assert resp.json()["file_url"] == "http://store/k"
    sent = stored.call_args.kwargs
    assert sent["filename"] == f"nota-de-voz.{extension}"
    with av.open(io.BytesIO(sent["data"])) as audio:
        stream = audio.streams.audio[0]
        assert stream.codec_context.name == {"ogg": "opus", "m4a": "aac"}[extension]
        assert stream.codec_context.channels == 1
        assert audio.duration / av.time_base == pytest.approx(2, abs=0.15)


async def test_what_is_not_a_recording_is_refused(client, db_session, monkeypatch):
    owner, hdrs = await _seeded(db_session)
    stored = AsyncMock()
    monkeypatch.setattr("app.domains.uploads.router.store_upload_blob", stored)
    url = f"/api/v1/accounts/{owner.account.id}/uploads/voice_note"
    for data in (b"", b"hola" * 100):
        resp = await client.post(
            url, headers=hdrs, files={"file": ("x", data)}, data={"extension": "ogg"}
        )
        assert resp.status_code == 422
    stored.assert_not_called()
