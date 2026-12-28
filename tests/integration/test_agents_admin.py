"""Integration tests for the agent admin endpoints.

Anchors:
  app/domains/accounts/router.py (POST/PATCH/DELETE /agents)
  app/domains/agents/service.py
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.core.security import verify_password
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.listeners import ActionCableListener
from app.domains.conversations.models import ConversationParticipant
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.inboxes.models import InboxMember
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.notifications.models import NotificationSetting
from app.domains.teams.models import Team, TeamMember
from app.domains.users.models import (
    ACCOUNT_USER_ROLE_ADMINISTRATOR,
    ACCOUNT_USER_ROLE_AGENT,
    AccessToken,
    AccountUser,
    User,
)
from app.main import app
from app.mcp.service import MCPAuthError, create_token, resolve_token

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


@pytest.fixture
def stub_invitation_mail():
    """Stub the SMTP send so tests don't hit MailHog (and stay deterministic)."""
    with patch(
        "app.core.mail.aiosmtplib.send",
        new_callable=AsyncMock,
    ) as send:
        yield send


async def _seed_admin(db_session, suffix: str = ""):
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@agents.example.com",
            account_name=f"Agents{suffix}",
            user_full_name=f"Admin{suffix}",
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


async def _seed_agent(db_session, suffix: str = ""):
    """Account with a non-admin agent — for permission tests."""
    owner = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"agent{suffix}@agents.example.com",
            account_name=f"AgentsA{suffix}",
            user_full_name=f"Agent{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    au = (
        await db_session.exec(
            select(AccountUser).where(
                AccountUser.account_id == owner.account.id,
                AccountUser.user_id == owner.user.id,
            )
        )
    ).first()
    assert au is not None
    au.role = ACCOUNT_USER_ROLE_AGENT
    db_session.add(au)
    await db_session.flush()
    headers, new_tokens = create_new_auth_token(
        user_tokens=owner.user.tokens, uid=owner.user.uid
    )
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    return owner, headers.as_response_headers()


# ---------------------------------------------------------------------------
# Invite happy path
# ---------------------------------------------------------------------------
async def test_invite_creates_user_account_user_and_token(
    client, db_session, stub_invitation_mail
):
    owner, headers = await _seed_admin(db_session)
    aid = owner.account.id

    res = await client.post(
        f"/api/v1/accounts/{aid}/agents",
        headers=headers,
        json={
            "agent": {
                "email": "newbie@example.com",
                "name": "Newbie",
                "role": "agent",
            }
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["email"] == "newbie@example.com"
    assert body["name"] == "Newbie"
    assert body["role"] == ACCOUNT_USER_ROLE_AGENT
    # ``confirmed`` is true because the invite skips Devise's
    # confirmation step (admin vouched). The reset_password flow sets
    # the password.
    assert body["confirmed"] is True

    # A User row exists with a reset_password_token.
    user = (
        await db_session.exec(
            select(User).where(User.email == "newbie@example.com")
        )
    ).first()
    assert user is not None
    assert user.reset_password_token is not None
    assert user.reset_password_sent_at is not None

    # An AccountUser row exists, with the inviter recorded.
    au = (
        await db_session.exec(
            select(AccountUser).where(
                AccountUser.account_id == aid, AccountUser.user_id == user.id
            )
        )
    ).first()
    assert au is not None
    assert au.role == ACCOUNT_USER_ROLE_AGENT
    assert au.inviter_id == owner.user.id

    # Email send was attempted exactly once.
    assert stub_invitation_mail.await_count == 1


async def test_an_invited_user_can_sign_in_and_get_live_updates(
    client, db_session, stub_invitation_mail
):
    owner, headers = await _seed_admin(db_session, "-tok")
    r = await client.post(
        f"/api/v1/accounts/{owner.account.id}/agents",
        headers=headers,
        json={"agent": {"email": "nueva@example.com", "name": "Nueva", "role": "agent"}},
    )
    assert r.status_code == 200, r.text
    user = (
        await db_session.exec(select(User).where(User.email == "nueva@example.com"))
    ).one()
    assert user.pubsub_token
    token = (
        await db_session.exec(
            select(AccessToken).where(
                AccessToken.owner_type == "User", AccessToken.owner_id == user.id
            )
        )
    ).first()
    assert token is not None and token.token


async def test_inviting_an_address_nobody_proved(client, db_session, stub_invitation_mail):
    """Whoever signed up with it doesn't come into this account: only the
    link of the invitation opens it."""
    owner, headers = await _seed_admin(db_session)
    guest = (
        await AccountBuilder(
            db_session,
            AccountBuilderParams(
                email="guest@agents.example.com",
                account_name="Theirs",
                user_full_name="Guest",
                user_password="Password123!",
                confirmed=False,
            ),
        ).perform()
    ).user
    before, guest.tokens = create_new_auth_token(guest.tokens, uid=guest.uid)
    guest.confirmation_token = "of-the-link-mailed-at-signup"
    db_session.add(guest)
    await db_session.flush()

    res = await client.post(
        f"/api/v1/accounts/{owner.account.id}/agents",
        headers=headers,
        json={"agent": {"email": "guest@agents.example.com", "name": "Guest", "role": "agent"}},
    )
    assert res.status_code == 200, res.text

    assert not verify_password("Password123!", guest.encrypted_password)
    assert guest.confirmation_token is None and guest.reset_password_token
    res = await client.get("/api/v1/profile", headers=before.as_response_headers())
    assert res.status_code == 401


async def test_invite_administrator_role(client, db_session, stub_invitation_mail):
    owner, headers = await _seed_admin(db_session, "-r")
    aid = owner.account.id

    res = await client.post(
        f"/api/v1/accounts/{aid}/agents",
        headers=headers,
        json={
            "agent": {
                "email": "admin2@example.com",
                "name": "Admin Dos",
                "role": "administrator",
            }
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["role"] == ACCOUNT_USER_ROLE_ADMINISTRATOR


# ---------------------------------------------------------------------------
# Invite — duplicate email rejected (422)
# ---------------------------------------------------------------------------
async def test_invite_dup_returns_422(client, db_session, stub_invitation_mail):
    owner, headers = await _seed_admin(db_session, "-d")
    aid = owner.account.id

    payload = {"agent": {"email": "dup@example.com", "name": "Dup"}}
    first = await client.post(
        f"/api/v1/accounts/{aid}/agents", headers=headers, json=payload
    )
    assert first.status_code == 200

    second = await client.post(
        f"/api/v1/accounts/{aid}/agents", headers=headers, json=payload
    )
    assert second.status_code == 422
    assert "already" in second.json()["message"].lower()


# ---------------------------------------------------------------------------
# Update role
# ---------------------------------------------------------------------------
async def test_update_role_promotes_agent_to_admin(
    client, db_session, stub_invitation_mail
):
    owner, headers = await _seed_admin(db_session, "-u")
    aid = owner.account.id

    invited = (
        await client.post(
            f"/api/v1/accounts/{aid}/agents",
            headers=headers,
            json={"agent": {"email": "promote@example.com", "name": "Promo"}},
        )
    ).json()

    res = await client.patch(
        f"/api/v1/accounts/{aid}/agents/{invited['id']}",
        headers=headers,
        json={"agent": {"role": "administrator", "name": "Promo Updated"}},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["role"] == ACCOUNT_USER_ROLE_ADMINISTRATOR
    assert body["name"] == "Promo Updated"


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------
async def test_delete_removes_account_user_but_keeps_user(
    client, db_session, stub_invitation_mail
):
    owner, headers = await _seed_admin(db_session, "-rm")
    aid = owner.account.id

    invited = (
        await client.post(
            f"/api/v1/accounts/{aid}/agents",
            headers=headers,
            json={"agent": {"email": "bye@example.com", "name": "Bye"}},
        )
    ).json()

    res = await client.delete(
        f"/api/v1/accounts/{aid}/agents/{invited['id']}", headers=headers
    )
    assert res.status_code == 200
    assert res.json() == {}

    # AccountUser row gone.
    au = (
        await db_session.exec(
            select(AccountUser).where(
                AccountUser.account_id == aid, AccountUser.user_id == invited["id"]
            )
        )
    ).first()
    assert au is None
    # User row stays.
    user = await db_session.get(User, invited["id"])
    assert user is not None
    assert user.email == "bye@example.com"


async def _work(db_session, account, user):
    """An inbox, a team, a followed and assigned conversation, notice
    settings and an API key of ``user`` in ``account``."""
    db_session.add(
        AccountUser(account_id=account.id, user_id=user.id, role=ACCOUNT_USER_ROLE_AGENT)
    )
    inbox = (
        await InboxBuilder(
            db_session,
            InboxBuilderParams(
                account=account,
                name="API",
                channel_type="api",
                channel_params={"webhook_url": "https://x.example.com"},
            ),
        ).perform()
    ).inbox
    team = Team(account_id=account.id, name=f"ventas {account.id}")
    contact = Contact(account_id=account.id, name="Lucía")
    db_session.add_all([team, contact])
    await db_session.flush()
    contact_inbox = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id=f"src-{contact.id}"
    ).perform()
    await db_session.refresh(contact_inbox, ["inbox"])
    conversation = await create_conversation(
        db_session, contact_inbox=contact_inbox, params=ConversationBuilderParams()
    )
    conversation.assignee_id = user.id
    db_session.add_all(
        [
            conversation,
            InboxMember(inbox_id=inbox.id, user_id=user.id),
            TeamMember(team_id=team.id, user_id=user.id),
            ConversationParticipant(
                account_id=account.id, user_id=user.id, conversation_id=conversation.id
            ),
            NotificationSetting(account_id=account.id, user_id=user.id),
        ]
    )
    await db_session.flush()
    key = await create_token(db_session, account_id=account.id, name="bot", user_id=user.id)
    return inbox, conversation, key.token


async def _live(db_session, inbox) -> list[str]:
    listener = ActionCableListener(db_session, None)  # type: ignore[arg-type]
    return await listener._inbox_member_tokens(inbox.id)


async def test_delete_takes_their_work_in_that_account_only(
    client, db_session, stub_invitation_mail
):
    owner, headers = await _seed_admin(db_session, "-work")
    elsewhere, _ = await _seed_admin(db_session, "-elsewhere")
    person = (await _seed_admin(db_session, "-person"))[0].user
    inbox, conversation, key = await _work(db_session, owner.account, person)
    kept_inbox, kept_conversation, kept_key = await _work(db_session, elsewhere.account, person)
    assert await _live(db_session, inbox) == [person.pubsub_token]
    assert (await resolve_token(db_session, token_value=key)).account.id == owner.account.id

    res = await client.delete(
        f"/api/v1/accounts/{owner.account.id}/agents/{person.id}", headers=headers
    )
    assert res.status_code == 200, res.text

    async def rows(model) -> list:
        return list(
            (await db_session.exec(select(model).where(model.user_id == person.id))).all()
        )

    assert [m.inbox_id for m in await rows(InboxMember)] == [kept_inbox.id]
    assert len(await rows(TeamMember)) == 1
    assert [p.account_id for p in await rows(ConversationParticipant)] == [elsewhere.account.id]
    assert [s.account_id for s in await rows(NotificationSetting)] == [elsewhere.account.id]
    await db_session.refresh(conversation)
    await db_session.refresh(kept_conversation)
    assert conversation.assignee_id is None
    assert kept_conversation.assignee_id == person.id
    with pytest.raises(MCPAuthError):
        await resolve_token(db_session, token_value=key)
    assert (await resolve_token(db_session, token_value=kept_key)).account.id == (
        elsewhere.account.id
    )


async def test_someone_out_of_the_account_hears_nothing_live(db_session):
    """Even with the inbox row still there (removed before it was cleaned)."""
    owner, _ = await _seed_admin(db_session, "-live")
    person = (await _seed_admin(db_session, "-gone"))[0].user
    inbox, _conversation, key = await _work(db_session, owner.account, person)
    link = (
        await db_session.exec(
            select(AccountUser).where(
                AccountUser.account_id == owner.account.id, AccountUser.user_id == person.id
            )
        )
    ).one()
    await db_session.delete(link)
    await db_session.flush()

    assert await _live(db_session, inbox) == []
    with pytest.raises(MCPAuthError):
        await resolve_token(db_session, token_value=key)


async def test_the_last_administrator_stays(client, db_session, stub_invitation_mail):
    owner, headers = await _seed_admin(db_session, "-last")
    aid, me = owner.account.id, owner.user.id
    invited = (
        await client.post(
            f"/api/v1/accounts/{aid}/agents",
            headers=headers,
            json={"agent": {"email": "second@example.com", "name": "Second"}},
        )
    ).json()

    demoted = await client.patch(
        f"/api/v1/accounts/{aid}/agents/{me}", headers=headers, json={"agent": {"role": "agent"}}
    )
    removed = await client.delete(f"/api/v1/accounts/{aid}/agents/{me}", headers=headers)
    for res in (demoted, removed):
        assert res.status_code == 422, res.text
        assert res.json()["code"] == "last_administrator"

    # With another one, either can go.
    promoted = await client.patch(
        f"/api/v1/accounts/{aid}/agents/{invited['id']}",
        headers=headers,
        json={"agent": {"role": "administrator"}},
    )
    assert promoted.status_code == 200, promoted.text
    demoted = await client.patch(
        f"/api/v1/accounts/{aid}/agents/{me}", headers=headers, json={"agent": {"role": "agent"}}
    )
    assert demoted.status_code == 200, demoted.text
    assert demoted.json()["role"] == ACCOUNT_USER_ROLE_AGENT


# ---------------------------------------------------------------------------
# Admin gate
# ---------------------------------------------------------------------------
async def test_agent_cannot_invite(client, db_session, stub_invitation_mail):
    owner, headers = await _seed_agent(db_session, "-ag")
    aid = owner.account.id

    res = await client.post(
        f"/api/v1/accounts/{aid}/agents",
        headers=headers,
        json={"agent": {"email": "blocked@example.com", "name": "Blocked"}},
    )
    assert res.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
async def test_invite_bad_email_422(client, db_session, stub_invitation_mail):
    owner, headers = await _seed_admin(db_session, "-bad")
    aid = owner.account.id

    res = await client.post(
        f"/api/v1/accounts/{aid}/agents",
        headers=headers,
        json={"agent": {"email": "not-an-email", "name": "X"}},
    )
    assert res.status_code == 422
