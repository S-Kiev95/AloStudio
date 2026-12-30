"""Agent admin: invite, role change, remove + invitation mailer.

Anchors:
  reference/chatwoot/app/builders/agent_builder.rb
  reference/chatwoot/app/controllers/api/v1/accounts/agents_controller.rb

Chatwoot's flow: AgentBuilder finds-or-creates a User with a random
password, devise sends a confirmation email, the invitee confirms +
runs the password reset flow to set their password — four steps for
the invitee.

We collapse that to one step. On invite we:

  1. Find or create the User (random initial password — never sent).
  2. Mark ``confirmed_at`` automatically (admin vouched for them).
  3. Mint a ``reset_password_token`` (Devise-compatible — same digest
     algorithm we use in :mod:`app.domains.auth.password_reset`).
  4. Send a single "you've been invited" email that links the invitee
     to ``/reset-password?token=<raw>`` to set their password.
  5. Link the User to the Account via an ``AccountUser`` row.

Clicking the link drops the user into the existing reset-password
flow which sets the password and signs them in.
"""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime
from email.message import EmailMessage

from sqlalchemy import delete, update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.i18n import has_locale, t, user_locale
from app.core.mail import action_mail, send_mail
from app.core.security import hash_password
from app.core.tokens import base58_token
from app.domains.accounts.models import Account
from app.domains.auth.password_reset import (
    _digest_token,
    _new_raw_token,
)
from app.domains.billing.extra_users import lower_extra_users, pay_extra_users
from app.domains.conversations.models import Conversation, ConversationParticipant
from app.domains.inboxes.models import Inbox, InboxMember
from app.domains.notifications.models import NotificationSetting
from app.domains.oauth.models import OAuthToken
from app.domains.teams.models import Team, TeamMember
from app.domains.users.models import (
    _ROLE_STR_TO_INT,
    ACCOUNT_USER_ROLE_ADMINISTRATOR,
    AccessToken,
    AccountUser,
    User,
)
from app.domains.users.service import set_password
from app.mcp.models import MCPToken

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class AgentAlreadyInAccount(Exception):
    """Raised when the email already maps to an AccountUser on this account."""


class LastAdministrator(Exception):
    """Raised when the change would leave the account without administrators."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
async def invite_agent(
    session: AsyncSession,
    *,
    account: Account,
    inviter: User,
    email: str,
    name: str,
    role: str = "agent",
    availability: int | None = None,
    auto_offline: bool | None = None,
    accept_extra_user: bool = False,
) -> tuple[User, AccountUser, str]:
    """Invite an agent to ``account``. Returns ``(user, account_user, raw_token)``.

    The ``raw_token`` is the once-only invitation token — returned so
    tests can exercise the link without scraping email. The router
    discards it; only the email recipient ever sees it.
    """
    normalized = email.strip().lower()
    role_int = _ROLE_STR_TO_INT.get(role, _ROLE_STR_TO_INT["agent"])

    assert account.id is not None

    # 1. Find or create the User.
    existing = (
        await session.exec(select(User).where(User.email == normalized))
    ).first()
    if existing is not None:
        user = existing
        # If they already belong to this account, the caller treats it
        # as a 422 / "already an agent".
        au = (
            await session.exec(
                select(AccountUser).where(
                    AccountUser.account_id == account.id,
                    AccountUser.user_id == user.id,
                )
            )
        ).first()
        if au is not None:
            raise AgentAlreadyInAccount()
        if user.confirmed_at is None:
            # Nobody proved the address yet: whoever signed up with it doesn't
            # come into this account with their password.
            set_password(user, secrets.token_urlsafe(32))
    else:
        # New user — random initial password (overwritten via reset).
        random_password = f"1!aA{secrets.token_urlsafe(12)}"
        user = User(
            email=normalized,
            uid=normalized,
            name=name,
            display_name=name,
            encrypted_password=hash_password(random_password),
            confirmed_at=datetime.now(UTC).replace(tzinfo=None),
            pubsub_token=base58_token(24),
        )
        session.add(user)
        await session.flush()
        # Signing in with a password needs it, as with AccountBuilder's users.
        session.add(
            AccessToken(owner_type="User", owner_id=user.id, token=base58_token(24))
        )

    # 2. Mint a reset-password token (Devise-compatible digest).
    raw_token = _new_raw_token()
    user.reset_password_token = _digest_token(raw_token)
    user.reset_password_sent_at = datetime.now(UTC).replace(tzinfo=None)
    session.add(user)

    # 3. Link to the account.
    au_kwargs: dict[str, object] = {
        "account_id": account.id,
        "user_id": user.id,
        "inviter_id": inviter.id,
        "role": role_int,
    }
    if availability is not None:
        au_kwargs["availability"] = availability
    if auto_offline is not None:
        au_kwargs["auto_offline"] = auto_offline
    account_user = AccountUser(**au_kwargs)
    session.add(account_user)
    await session.flush()
    await pay_extra_users(session, account.id, accepted=accept_extra_user)

    # 4. Fire-and-forget the email.
    await _send_invitation_email(
        invitee=user, inviter=inviter, account=account, raw_token=raw_token
    )

    return user, account_user, raw_token


async def update_account_user_role(
    session: AsyncSession,
    *,
    account_user: AccountUser,
    name: str | None,
    role: str | None,
    availability: int | None,
    auto_offline: bool | None,
    user: User,
) -> tuple[User, AccountUser]:
    """Patch the AccountUser + (optionally) the User.name. Returns both."""
    if role is not None:
        new_role = _ROLE_STR_TO_INT.get(role, account_user.role)
        if new_role != ACCOUNT_USER_ROLE_ADMINISTRATOR:
            await _keep_an_administrator(session, account_user)
        account_user.role = new_role
    if availability is not None:
        account_user.availability = availability
    if auto_offline is not None:
        account_user.auto_offline = auto_offline
    if name is not None:
        user.name = name
        session.add(user)
    session.add(account_user)
    await session.flush()
    return user, account_user


async def remove_account_user(
    session: AsyncSession, *, account_user: AccountUser
) -> None:
    """Drop the AccountUser link and what hung from it in this account
    (Chatwoot's ``Agents::DestroyJob``): their notice settings, inboxes and
    teams, the conversations assigned to them, the apps they authorized and
    the API keys they made. The User row stays (they may belong
    to other accounts; the existing destroy_user task in Chatwoot's
    delayed-job runs only when there are zero remaining links — we
    leave that orphan-sweep to a follow-up worker)."""
    await _keep_an_administrator(session, account_user)
    account_id, user_id = account_user.account_id, account_user.user_id
    inboxes = select(Inbox.id).where(Inbox.account_id == account_id)
    teams = select(Team.id).where(Team.account_id == account_id)
    for stmt in (
        delete(InboxMember).where(
            col(InboxMember.user_id) == user_id, col(InboxMember.inbox_id).in_(inboxes)
        ),
        delete(TeamMember).where(
            col(TeamMember.user_id) == user_id, col(TeamMember.team_id).in_(teams)
        ),
        delete(ConversationParticipant).where(
            col(ConversationParticipant.user_id) == user_id,
            col(ConversationParticipant.account_id) == account_id,
        ),
        delete(NotificationSetting).where(
            col(NotificationSetting.user_id) == user_id,
            col(NotificationSetting.account_id) == account_id,
        ),
        update(Conversation)
        .where(
            col(Conversation.assignee_id) == user_id,
            col(Conversation.account_id) == account_id,
        )
        .values(assignee_id=None),
        update(OAuthToken)
        .where(
            col(OAuthToken.user_id) == user_id,
            col(OAuthToken.account_id) == account_id,
            col(OAuthToken.revoked_at).is_(None),
        )
        .values(revoked_at=datetime.now(UTC)),
        delete(MCPToken).where(
            col(MCPToken.user_id) == user_id, col(MCPToken.account_id) == account_id
        ),
    ):
        await session.exec(stmt)  # type: ignore[call-overload]
    await session.delete(account_user)
    await session.flush()
    await lower_extra_users(session, account_id)


async def _keep_an_administrator(session: AsyncSession, account_user: AccountUser) -> None:
    """Raise if ``account_user`` is the account's only administrator. Their
    rows stay locked until the commit, so two people can't take each other
    off at once."""
    if account_user.role != ACCOUNT_USER_ROLE_ADMINISTRATOR:
        return
    administrators = (
        await session.exec(
            select(AccountUser.id)
            .where(
                AccountUser.account_id == account_user.account_id,
                AccountUser.role == ACCOUNT_USER_ROLE_ADMINISTRATOR,
            )
            .with_for_update()
        )
    ).all()
    if set(administrators) <= {account_user.id}:
        raise LastAdministrator()


# ---------------------------------------------------------------------------
# Mailer
# ---------------------------------------------------------------------------
def _build_invitation_email(
    *,
    invitee: User,
    inviter: User,
    account: Account,
    raw_token: str,
) -> EmailMessage:
    settings = get_settings()
    reset_url = (
        f"{settings.app_base_url.rstrip('/')}/reset-password?token={raw_token}"
    )
    # Someone just invited has not chosen a language yet: write in the
    # inviter's, the one the team works in.
    locale = user_locale(invitee) if has_locale(invitee) else user_locale(inviter)
    return action_mail(
        locale,
        to=invitee.email or "",
        subject=t(locale, "invite.subject", account=account.name),
        name=invitee.name or invitee.email or "",
        body=t(
            locale,
            "invite.body",
            inviter=inviter.name,
            account=account.name,
            link=reset_url,
        ),
        link=reset_url,
        action=t(locale, "invite.action"),
    )


async def _send_invitation_email(
    *,
    invitee: User,
    inviter: User,
    account: Account,
    raw_token: str,
) -> None:
    """Send the invitation email via SMTP. Failures are logged, never raised.

    The user is created and tokenised even if delivery fails — admin can
    resend or surface the link directly via the database in dev (we also
    return the ``raw_token`` from :func:`invite_agent` for tests).
    """
    if not invitee.email:
        return

    msg = _build_invitation_email(
        invitee=invitee, inviter=inviter, account=account, raw_token=raw_token
    )

    await send_mail(msg, context=f"agents.invite account_id={account.id}")


__all__ = [
    "AgentAlreadyInAccount",
    "LastAdministrator",
    "invite_agent",
    "remove_account_user",
    "update_account_user_role",
]
