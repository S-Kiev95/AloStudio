"""HTTP + service tests for the password reset flow.

Parity anchors:
  * ``POST /auth/password`` → always 200, generic body — no email
    enumeration (Chatwoot's ``DeviseOverrides::PasswordsController#create``).
  * ``PUT /auth/password`` → on success emits ``_user.json.jbuilder`` body
    + devise-token-auth headers; on bad token 422 with
    ``{"message": "Invalid token", "redirect_url": "/"}``.
  * Password reset invalidates every existing devise-token-auth session
    (``remove_tokens_after_password_reset = true``).
  * Expired tokens (> 6h) are rejected.
  * An unconfirmed user becomes confirmed as a side effect of a
    successful reset (Devise Recoverable quirk).

Ours: few of these mails per address and per source.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import aiosmtplib
import pytest
from httpx import ASGITransport, AsyncClient

from app.core import throttle
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.mail import send_mail, system_message, wait_for_pending_mail
from app.core.security import verify_password
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.auth.password_reset import (
    _digest_token,
    consume_password_reset,
    request_password_reset,
)
from app.main import app

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("fresh_counts")]


def _mail():
    return system_message(to="a@example.com", subject="Hola", body="Prueba")


@pytest.fixture(autouse=True)
def sent_mail():
    """Capture the mails the flow sends instead of reaching an SMTP server."""
    with patch("app.core.mail.aiosmtplib.send", new_callable=AsyncMock) as send:
        yield send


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
async def seeded_user(db_session):
    result = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="forgetful@rocket.example.com",
            account_name="Forgetful Labs",
            user_full_name="Forgetful",
            user_password="OriginalPass1!",
            confirmed=True,
        ),
    ).perform()
    return result.user


async def test_request_reset_stores_digest_never_raw(db_session, seeded_user):
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None
    # The raw is returned to the caller (simulates the mailer pickup) but
    # the DB stores only the HMAC digest.
    await db_session.refresh(seeded_user)
    assert seeded_user.reset_password_token is not None
    assert seeded_user.reset_password_token != issued.raw_token
    assert seeded_user.reset_password_token == _digest_token(issued.raw_token)
    assert seeded_user.reset_password_sent_at is not None


async def test_request_reset_endpoint_always_returns_200(client, db_session, seeded_user):
    resp = await client.post(
        "/auth/password", json={"email": "forgetful@rocket.example.com"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "instructions" in body["message"].lower()


async def test_request_reset_for_unknown_email_does_not_leak(client):
    """No enumeration: same 200 + same body for an email we've never seen."""
    resp = await client.post(
        "/auth/password", json={"email": "never-seen@rocket.example.com"}
    )
    assert resp.status_code == 200
    assert "instructions" in resp.json()["message"].lower()


async def test_apply_reset_happy_path(client, db_session, seeded_user):
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None

    resp = await client.put(
        "/auth/password",
        json={
            "reset_password_token": issued.raw_token,
            "password": "BrandNewPass2@",
            "password_confirmation": "BrandNewPass2@",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["data"]["email"] == "forgetful@rocket.example.com"

    # Response headers carry a freshly-minted devise-token-auth session.
    assert resp.headers.get("access-token")
    assert resp.headers.get("client")
    assert resp.headers.get("uid") == "forgetful@rocket.example.com"

    # New password works, old one doesn't, reset columns cleared.
    await db_session.refresh(seeded_user)
    assert verify_password("BrandNewPass2@", seeded_user.encrypted_password)
    assert not verify_password("OriginalPass1!", seeded_user.encrypted_password)
    assert seeded_user.reset_password_token is None
    assert seeded_user.reset_password_sent_at is None


async def test_apply_reset_rejects_bad_token(client, seeded_user):
    resp = await client.put(
        "/auth/password",
        json={
            "reset_password_token": "totally-made-up-token",
            "password": "BrandNewPass2@",
            "password_confirmation": "BrandNewPass2@",
        },
    )
    assert resp.status_code == 422
    # Body matches Ruby ``render json: {message: ..., redirect_url: ...}``
    # exactly — no FastAPI ``detail`` wrapper.
    assert resp.json() == {"message": "Invalid token", "redirect_url": "/", "code": "invalid_token"}


async def test_apply_reset_rejects_confirmation_mismatch(client, db_session, seeded_user):
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None
    resp = await client.put(
        "/auth/password",
        json={
            "reset_password_token": issued.raw_token,
            "password": "BrandNewPass2@",
            "password_confirmation": "DifferentPass3#",
        },
    )
    assert resp.status_code == 422


async def test_apply_reset_invalidates_existing_sessions(client, db_session, seeded_user):
    """``remove_tokens_after_password_reset = true`` — existing devices log out."""
    # Mint a device session up front.
    old_headers, new_tokens = create_new_auth_token(
        user_tokens=seeded_user.tokens, uid=seeded_user.uid
    )
    seeded_user.tokens = new_tokens
    db_session.add(seeded_user)
    await db_session.flush()

    # Confirm the old session works against a protected endpoint.
    ok = await client.get(
        "/api/v1/profile", headers=old_headers.as_response_headers()
    )
    assert ok.status_code == 200
    live = seeded_user.pubsub_token

    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None

    resp = await client.put(
        "/auth/password",
        json={
            "reset_password_token": issued.raw_token,
            "password": "BrandNewPass2@",
        },
    )
    assert resp.status_code == 200

    # Old device's headers are now rejected.
    gone = await client.get(
        "/api/v1/profile", headers=old_headers.as_response_headers()
    )
    assert gone.status_code == 401
    # Nor does it go on hearing the live updates.
    assert seeded_user.pubsub_token != live


@pytest.mark.parametrize("password", ["Short1!", "ñ" * 37])
async def test_a_new_password_has_to_fit(client, db_session, seeded_user, password):
    """Eight letters at least, and bcrypt takes 72 bytes: ``ñ`` is two."""
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None

    async def choose(password: str) -> int:
        resp = await client.put(
            "/auth/password",
            json={"reset_password_token": issued.raw_token, "password": password},
        )
        return resp.status_code

    assert await choose(password) == 422
    # The link is still good for another one.
    assert await choose("BrandNewPass2@") == 200


async def test_apply_reset_rejects_expired_token(client, db_session, seeded_user):
    """reset_password_sent_at older than 6h -> 422 even with a known token."""
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None
    seeded_user.sign_in_count = 1
    # Back-date the timestamp just past the window (Devise default 6h).
    seeded_user.reset_password_sent_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=6, minutes=1)
    db_session.add(seeded_user)
    await db_session.flush()

    resp = await client.put(
        "/auth/password",
        json={
            "reset_password_token": issued.raw_token,
            "password": "BrandNewPass2@",
        },
    )
    assert resp.status_code == 422


async def test_an_invitation_link_still_works_the_next_day(
    client, db_session, seeded_user
):
    """Someone who never signed in has days to answer the invitation."""
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None
    seeded_user.sign_in_count = 0
    seeded_user.reset_password_sent_at = datetime.now(UTC).replace(
        tzinfo=None
    ) - timedelta(hours=20)
    db_session.add(seeded_user)
    await db_session.flush()

    resp = await client.put(
        "/auth/password",
        json={"reset_password_token": issued.raw_token, "password": "BrandNewPass2@"},
    )
    assert resp.status_code == 200


async def test_an_invitation_link_expires_after_a_week(client, db_session, seeded_user):
    issued = await request_password_reset(db_session, "forgetful@rocket.example.com")
    assert issued is not None
    seeded_user.sign_in_count = 0
    seeded_user.reset_password_sent_at = datetime.now(UTC).replace(
        tzinfo=None
    ) - timedelta(days=8)
    db_session.add(seeded_user)
    await db_session.flush()

    resp = await client.put(
        "/auth/password",
        json={"reset_password_token": issued.raw_token, "password": "BrandNewPass2@"},
    )
    assert resp.status_code == 422


async def test_a_mail_is_sent_again_when_the_server_fails_for_a_moment(
    seeded_user, sent_mail, monkeypatch
):
    monkeypatch.setattr("app.core.mail._RETRY_SECONDS", (0, 0))
    sent_mail.side_effect = [
        aiosmtplib.SMTPConnectTimeoutError("Timed out connecting"),
        None,
    ]
    assert await send_mail(_mail(), context="test") is True
    assert sent_mail.await_count == 2


async def test_it_gives_up_after_the_retries(seeded_user, sent_mail, monkeypatch):
    monkeypatch.setattr("app.core.mail._RETRY_SECONDS", (0, 0))
    sent_mail.side_effect = OSError("connection refused")
    assert await send_mail(_mail(), context="test") is False
    assert sent_mail.await_count == 3


async def test_a_rejected_login_is_not_retried(seeded_user, sent_mail, monkeypatch):
    monkeypatch.setattr("app.core.mail._RETRY_SECONDS", (0, 0))
    sent_mail.side_effect = aiosmtplib.SMTPAuthenticationError(535, "bad credentials")
    assert await send_mail(_mail(), context="test") is False
    assert sent_mail.await_count == 1


async def test_apply_reset_confirms_unconfirmed_user(client, db_session):
    """Recoverable side effect: resetting an unconfirmed user's password
    also stamps ``confirmed_at``."""
    # Build an unconfirmed user directly (AccountBuilder supports this).
    built = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="pending@rocket.example.com",
            account_name="Pending Inc",
            user_full_name="Pending",
            user_password="OriginalPass1!",
            confirmed=False,
        ),
    ).perform()
    assert built.user.confirmed_at is None

    issued = await request_password_reset(db_session, "pending@rocket.example.com")
    assert issued is not None

    resp = await client.put(
        "/auth/password",
        json={
            "reset_password_token": issued.raw_token,
            "password": "BrandNewPass2@",
        },
    )
    assert resp.status_code == 200
    await db_session.refresh(built.user)
    assert built.user.confirmed_at is not None


async def test_service_returns_none_for_unknown_email(db_session):
    """Service-level path: unknown email -> None (no leak from the router)."""
    got = await request_password_reset(db_session, "nobody@rocket.example.com")
    assert got is None


async def test_service_consume_returns_none_for_bad_token(db_session, seeded_user):
    got = await consume_password_reset(
        db_session, raw_token="wrong", password="anything"
    )
    assert got is None


async def test_reset_request_emails_the_link(client, seeded_user, sent_mail):
    r = await client.post("/auth/password", json={"email": "forgetful@rocket.example.com"})
    await wait_for_pending_mail()

    assert r.status_code == 200
    (call,) = sent_mail.await_args_list
    msg = call.args[0]
    assert msg["To"] == "forgetful@rocket.example.com"
    base = get_settings().app_base_url.rstrip("/")
    assert f"{base}/reset-password?token=" in msg.get_body(("plain",)).get_content()

    # An unknown email answers the same and sends nothing.
    r = await client.post("/auth/password", json={"email": "nobody@rocket.example.com"})
    await wait_for_pending_mail()
    assert r.status_code == 200
    assert sent_mail.await_count == 1


@pytest.mark.parametrize(
    "email", ["forgetful@rocket.example.com", "nobody@rocket.example.com"]
)
async def test_one_mailbox_gets_few_of_these(client, seeded_user, sent_mail, email):
    for _ in range(throttle.MAILS_PER_EMAIL):
        assert (await client.post("/auth/password", json={"email": email})).status_code == 200

    # With and without an account, so the answer doesn't tell.
    resp = await client.post("/auth/password", json={"email": email.title()})
    assert (resp.status_code, resp.json()["code"]) == (429, "too_many_requests")
    # The other mails, and the other addresses, have their own count.
    resp = await client.post("/resend_confirmation", json={"email": email})
    assert resp.status_code == 204
    resp = await client.post("/auth/password", json={"email": "third@rocket.example.com"})
    assert resp.status_code == 200


async def test_one_source_mails_few_addresses(client, monkeypatch):
    monkeypatch.setattr(throttle, "MAILS_PER_ADDRESS", 2)

    async def ask(name: str, source: str) -> int:
        resp = await client.post(
            "/auth/password",
            json={"email": f"{name}@rocket.example.com"},
            headers={"X-Forwarded-For": source},
        )
        return resp.status_code

    assert [await ask(name, "203.0.113.7") for name in "abc"] == [200, 200, 429]
    assert await ask("c", "198.51.100.9") == 200


async def test_a_mail_server_failure_does_not_fail_the_request(
    client, seeded_user, sent_mail, monkeypatch
):
    monkeypatch.setattr("app.core.mail._RETRY_SECONDS", (0, 0))
    sent_mail.side_effect = OSError("connection refused")

    r = await client.post("/auth/password", json={"email": "forgetful@rocket.example.com"})
    await wait_for_pending_mail()

    assert r.status_code == 200

