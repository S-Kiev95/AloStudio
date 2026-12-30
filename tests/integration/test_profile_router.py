"""HTTP-level tests for ``GET /api/v1/profile`` + ``PUT /api/v1/profile``.

Parity anchors:
  * ``profiles_controller.rb#show`` → ``show.json.jbuilder`` → ``_user.json.jbuilder``.
  * ``profiles_controller.rb#update`` — wraps body in ``profile:``, branches
    on password presence requiring ``current_password`` match.
  * Missing / bad devise-token-auth headers → 401 with devise-token-auth
    envelope.

Ours: a new email needs the code sent to it (``/api/v1/profile/email``).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core import throttle
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.core.mail import wait_for_pending_mail
from app.core.security import verify_password
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.users.models import User
from app.main import app

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("fresh_counts")]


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
async def authed(db_session):
    """Seed a user + mint a devise-token-auth session; return (user, headers).

    Mirrors what ``/auth/sign_in`` does in production: AccountBuilder makes
    the row, then ``create_new_auth_token`` stamps ``user.tokens`` with the
    bcrypt-hashed token. We return the raw header triple to attach to the
    outbound request.
    """
    result = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="me@rocket.example.com",
            account_name="My Workspace",
            user_full_name="Me Myself",
            user_password="Password123!",
            confirmed=True,
            locale="en",
        ),
    ).perform()

    headers, new_tokens = create_new_auth_token(
        user_tokens=result.user.tokens, uid=result.user.uid
    )
    result.user.tokens = new_tokens
    db_session.add(result.user)
    await db_session.flush()

    return result.user, headers.as_response_headers()


async def test_show_profile_requires_auth(client):
    resp = await client.get("/api/v1/profile")
    assert resp.status_code == 401
    # Mirrors devise's ``authenticate_user!`` envelope — unwrapped
    # ``{"errors": [...]}`` (NOT the bad-creds string, which is
    # reserved for the ``/auth/sign_in`` failure path).
    assert resp.json() == {
        "errors": ["You need to sign in or sign up before continuing."],
        "code": "sign_in_required",
    }


async def test_show_profile_returns_current_user(client, authed):
    user, headers = authed
    resp = await client.get("/api/v1/profile", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["email"] == "me@rocket.example.com"
    assert data["id"] == user.id
    assert data["role"] == 1  # administrator
    assert len(data["accounts"]) == 1
    # Someone new: the panel shows them around, once.
    assert data["ui_settings"] == {"tour": "pending"}


async def test_show_profile_rejects_bad_token(client, authed):
    _, headers = authed
    bad = dict(headers)
    bad["access-token"] = "definitely-not-the-right-one"
    resp = await client.get("/api/v1/profile", headers=bad)
    assert resp.status_code == 401


async def test_show_profile_rejects_wrong_client(client, authed):
    _, headers = authed
    bad = dict(headers)
    bad["client"] = "unknown-client-id"
    resp = await client.get("/api/v1/profile", headers=bad)
    assert resp.status_code == 401


async def test_update_profile_fields(client, authed, db_session):
    user, headers = authed
    resp = await client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "profile": {
                "name": "Renamed Person",
                "display_name": "RP",
                "message_signature": "Cheers, RP",
                "ui_settings": {"theme": "dark"},
            }
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["name"] == "Renamed Person"
    assert data["display_name"] == "RP"
    assert data["available_name"] == "RP"  # display_name wins
    assert data["message_signature"] == "Cheers, RP"
    assert data["ui_settings"] == {"theme": "dark"}

    await db_session.refresh(user)
    assert user.name == "Renamed Person"
    assert user.ui_settings == {"theme": "dark"}


async def test_update_profile_password_requires_current_password(client, authed):
    _, headers = authed
    resp = await client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "profile": {
                "password": "NewPassword456!",
                "current_password": "wrong-old-password",
            }
        },
    )
    assert resp.status_code == 422
    assert resp.json() == {"message": "Invalid current password", "code": "wrong_password"}


async def test_update_profile_rotates_password(client, authed, db_session):
    user, headers = authed
    resp = await client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "profile": {
                "password": "NewPassword456!",
                "password_confirmation": "NewPassword456!",
                "current_password": "Password123!",
            }
        },
    )
    assert resp.status_code == 200, resp.text

    await db_session.refresh(user)
    assert verify_password("NewPassword456!", user.encrypted_password)
    assert not verify_password("Password123!", user.encrypted_password)


async def _another_session(db_session, user) -> dict[str, str]:
    headers, user.tokens = create_new_auth_token(user.tokens, uid=user.uid)
    db_session.add(user)
    await db_session.flush()
    return headers.as_response_headers()


async def _gets_in(client, headers) -> bool:
    return (await client.get("/api/v1/profile", headers=headers)).status_code == 200


async def test_a_new_password_ends_what_the_old_one_opened(client, authed, db_session):
    user, headers = authed
    elsewhere = await _another_session(db_session, user)
    live = user.pubsub_token
    user.reset_password_token = "of-a-link-already-mailed"
    db_session.add(user)
    await db_session.flush()

    resp = await client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "profile": {"password": "NewPassword456!", "current_password": "Password123!"}
        },
    )
    assert resp.status_code == 200, resp.text

    # Whoever changed it stays in.
    assert await _gets_in(client, headers)
    assert not await _gets_in(client, elsewhere)
    assert user.pubsub_token != live
    assert user.reset_password_token is None


# ---------------------------------------------------------------------------
# A new email
# ---------------------------------------------------------------------------
NEW_EMAIL = "new@rocket.example.com"


@pytest.fixture
def mailed():
    with patch("app.core.mail.aiosmtplib.send", new_callable=AsyncMock) as send:
        yield send


async def _ask(client, headers, email: str = NEW_EMAIL, password: str = "Password123!"):
    return await client.post(
        "/api/v1/profile/email",
        headers=headers,
        json={"email": email, "current_password": password},
    )


async def _answer(client, headers, challenge: str, code: str):
    return await client.put(
        "/api/v1/profile/email", headers=headers, json={"challenge": challenge, "code": code}
    )


async def _asked(client, headers, mailed) -> tuple[str, str]:
    """``(challenge, code)`` of the change they asked for."""
    resp = await _ask(client, headers)
    assert resp.status_code == 200, resp.text
    await wait_for_pending_mail()
    mail = mailed.call_args.args[0]
    assert mail["To"] == NEW_EMAIL
    return resp.json()["challenge"], mail["Subject"].split()[0]


async def test_the_email_changes_with_the_code_sent_to_it(client, authed, db_session, mailed):
    user, headers = authed
    elsewhere = await _another_session(db_session, user)
    challenge, code = await _asked(client, headers, mailed)

    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    resp = await _answer(client, headers, challenge, wrong)
    assert (resp.status_code, resp.json()["code"]) == (422, "wrong_code")
    assert (user.email, user.uid) == ("me@rocket.example.com",) * 2

    resp = await _answer(client, headers, challenge, code)
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["email"] == NEW_EMAIL
    assert (user.email, user.uid) == (NEW_EMAIL, NEW_EMAIL)

    # The answer brings the session that goes on. The ones before are over,
    # with either name.
    assert await _gets_in(client, {n: resp.headers[n] for n in ("access-token", "client", "uid")})
    for before in (headers, elsewhere):
        assert not await _gets_in(client, before)
        assert not await _gets_in(client, {**before, "uid": NEW_EMAIL})

    # Whoever reads the address it had finds out.
    await wait_for_pending_mail()
    notice = mailed.call_args.args[0]
    assert notice["To"] == "me@rocket.example.com"
    assert NEW_EMAIL in notice.get_body(("plain",)).get_content()


async def test_an_email_that_cannot_be_theirs(client, authed, db_session, mailed):
    user, headers = authed
    resp = await _ask(client, headers, password="adivinanza")
    assert (resp.status_code, resp.json()["code"]) == (422, "wrong_password")

    await _somebody_else(db_session)
    resp = await _ask(client, headers, email="Other@rocket.example.com")
    assert (resp.status_code, resp.json()["code"]) == (422, "email_taken")

    # Nor with the rest of the profile, where it goes unproved.
    resp = await client.put(
        "/api/v1/profile", headers=headers, json={"profile": {"email": NEW_EMAIL}}
    )
    assert (resp.status_code, resp.json()["code"]) == (422, "email_unconfirmed")
    resp = await client.put(
        "/api/v1/profile",
        headers=headers,
        json={"profile": {"name": "Same email", "email": "Me@rocket.example.com"}},
    )
    assert resp.status_code == 200, resp.text

    assert user.email == "me@rocket.example.com"
    await wait_for_pending_mail()
    mailed.assert_not_called()


async def _somebody_else(db_session, email: str = "other@rocket.example.com") -> User:
    built = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=email,
            account_name="Other",
            user_full_name="Somebody Else",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    return built.user


async def test_a_code_is_only_for_who_asked_for_it(client, authed, db_session, mailed):
    _, headers = authed
    other = await _somebody_else(db_session)
    theirs = await _another_session(db_session, other)
    challenge, code = await _asked(client, headers, mailed)

    resp = await _answer(client, theirs, challenge, code)
    assert (resp.status_code, resp.json()["code"]) == (422, "wrong_code")
    assert other.email == "other@rocket.example.com"
    assert (await _answer(client, headers, challenge, code)).status_code == 200


async def test_somebody_signs_up_with_it_meanwhile(client, authed, db_session, mailed):
    user, headers = authed
    challenge, code = await _asked(client, headers, mailed)
    await _somebody_else(db_session, NEW_EMAIL)

    resp = await _answer(client, headers, challenge, code)
    assert (resp.status_code, resp.json()["code"]) == (422, "email_taken")
    assert user.email == "me@rocket.example.com"


async def test_guessing_the_password_counts_with_the_sign_ins(client, authed, mailed):
    _, headers = authed
    for _ in range(throttle.EMAIL_LIMIT):
        assert (await _ask(client, headers, password="adivinanza")).status_code == 422

    resp = await _ask(client, headers)
    assert (resp.status_code, resp.json()["code"]) == (429, "too_many_attempts")
    resp = await client.post(
        "/auth/sign_in", json={"email": "me@rocket.example.com", "password": "Password123!"}
    )
    assert resp.status_code == 429
    mailed.assert_not_called()


async def test_update_profile_merges_custom_attributes(client, authed, db_session):
    user, headers = authed
    # Seed an unrelated custom attribute so we can prove merge (not replace).
    user.custom_attributes = {"industry": "saas"}
    db_session.add(user)
    await db_session.flush()

    resp = await client.put(
        "/api/v1/profile",
        headers=headers,
        json={"profile": {"phone_number": "+1-555-0100"}},
    )
    assert resp.status_code == 200

    fresh = (
        await db_session.exec(select(User).where(User.id == user.id))
    ).one()
    assert fresh.custom_attributes == {"industry": "saas", "phone_number": "+1-555-0100"}


async def test_update_profile_sets_and_clears_avatar(client, authed, db_session):
    user, headers = authed
    url = "https://cdn.example.com/avatars/me.png"
    resp = await client.put(
        "/api/v1/profile", headers=headers, json={"profile": {"avatar_url": url}}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["avatar_url"] == url
    await db_session.refresh(user)
    assert user.avatar_url == url

    # An empty string clears the avatar (stored as NULL, presented as "").
    cleared = await client.put(
        "/api/v1/profile", headers=headers, json={"profile": {"avatar_url": ""}}
    )
    assert cleared.status_code == 200
    assert cleared.json()["data"]["avatar_url"] == ""
    await db_session.refresh(user)
    assert user.avatar_url is None


async def test_avatar_surfaces_as_agent_thumbnail(client, authed):
    user, headers = authed
    url = "https://cdn.example.com/avatars/me.png"
    await client.put(
        "/api/v1/profile", headers=headers, json={"profile": {"avatar_url": url}}
    )
    profile = (
        await client.get("/api/v1/profile", headers=headers)
    ).json()["data"]
    account_id = profile["accounts"][0]["id"]
    agents = (
        await client.get(
            f"/api/v1/accounts/{account_id}/agents", headers=headers
        )
    ).json()
    me = next(a for a in agents if a["id"] == user.id)
    assert me["thumbnail"] == url
