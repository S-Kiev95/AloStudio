"""Token management + auth resolution for the MCP layer.

Owns:
  * Token minting (returns a fresh 32-char URL-safe random) and
    rotation.
  * Auth resolution: takes a Bearer token (an "API y MCP" token or an
    OAuth access token), returns the bound :class:`MCPContext` or raises.
  * ``last_used_at`` bookkeeping on each successful resolve.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.accounts.models import Account
from app.domains.billing.service import has_paid_access
from app.domains.oauth import service as oauth
from app.domains.users.models import AccountUser, User
from app.mcp.context import MCPContext
from app.mcp.models import MCP_TOKEN_PREFIX, MCPToken, hash_mcp_token

_VALID_TOKEN_SCOPES = frozenset({"read", "operate", "write", "admin"})


class MCPAuthError(Exception):
    """Raised when a token doesn't resolve to a valid context."""


def mint_token() -> str:
    """Generate a prefixed URL-safe random token (32 bytes encoded)."""
    return f"{MCP_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


async def create_token(
    session: AsyncSession,
    *,
    account_id: int,
    name: str,
    scope: str = "read",
    user_id: int | None = None,
) -> MCPToken:
    """Mint and persist a new MCP token bound to ``account_id`` (SHA-256 at rest)."""
    if scope not in _VALID_TOKEN_SCOPES:
        raise ValueError(f"invalid scope: {scope!r}")
    raw = mint_token()
    row = MCPToken(
        account_id=account_id,
        user_id=user_id,
        name=name,
        token_hash=hash_mcp_token(raw),
        scope=scope,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    row._raw_token = raw
    return row


async def list_tokens(
    session: AsyncSession, *, account_id: int
) -> list[MCPToken]:
    return list(
        (
            await session.exec(
                select(MCPToken)
                .where(MCPToken.account_id == account_id)
                .order_by(MCPToken.id.asc())
            )
        ).all()
    )


async def revoke_token(
    session: AsyncSession, *, token: MCPToken
) -> None:
    await session.delete(token)
    await session.flush()


async def update_token(
    session: AsyncSession,
    *,
    token: MCPToken,
    name: str | None = None,
    scope: str | None = None,
) -> MCPToken:
    """Rename / re-scope an existing token. Leaves the secret untouched."""
    if name is not None:
        token.name = name
    if scope is not None:
        if scope not in _VALID_TOKEN_SCOPES:
            raise ValueError(f"invalid scope: {scope!r}")
        token.scope = scope
    session.add(token)
    await session.flush()
    await session.refresh(token)
    return token


async def rotate_token(
    session: AsyncSession, *, token: MCPToken
) -> MCPToken:
    """Mint a fresh secret in place (stored hashed; raw secret exposed once)."""
    raw = mint_token()
    token.token_hash = hash_mcp_token(raw)
    session.add(token)
    await session.flush()
    await session.refresh(token)
    token._raw_token = raw
    return token


async def resolve_token(
    session: AsyncSession, *, token_value: str
) -> MCPContext:
    """Look up the Bearer token, resolve to a context, stamp
    ``last_used_at``.

    Raises :class:`MCPAuthError` for any failure (unknown token, bound
    account/user missing, etc.) so the middleware can return a single
    canonical 401-style response.
    """
    if not token_value or len(token_value) > 512 or token_value.startswith("sha256:"):
        raise MCPAuthError("malformed token")

    if token_value.startswith(oauth.ACCESS_TOKEN_PREFIX):
        # An app the user authorized (OAuth): it acts as that user, with
        # the scope granted, capped by their role.
        grant = await oauth.resolve_access_token(session, token_value)
        if grant is None:
            raise MCPAuthError("invalid or expired access token")
        assert grant.account.id is not None
        if not await has_paid_access(session, grant.account.id):
            raise MCPAuthError("account without an active plan")
        await session.flush()
        return MCPContext(
            user=grant.user,
            account=grant.account,
            scope=grant.scope,  # type: ignore[arg-type]
            session=session,
            app_name=grant.app_name,
            auth_kind="oauth",
            # It acts as that person: their role's view of the account.
            user_scoped=True,
        )

    hashed = hash_mcp_token(token_value)
    row = (
        await session.exec(
            select(MCPToken).where(
                MCPToken.token_hash.in_([hashed, token_value])  # type: ignore[attr-defined]
            )
        )
    ).first()
    if row is None:
        raise MCPAuthError("unknown token")
    if row.token_hash != hashed:
        row.token_hash = hashed

    account = await session.get(Account, row.account_id)
    if account is None:
        raise MCPAuthError("account no longer exists")
    # F2 multitenant: same rule as the API (402 there).
    assert account.id is not None
    if not await has_paid_access(session, account.id):
        raise MCPAuthError("account without an active plan")

    # ``user_id`` is optional on the token — we don't fail when the
    # column is null, but we do try to resolve the user for context
    # binding so logs / audits get a name to display.
    user: User | None = None
    if row.user_id is not None:
        member = await session.exec(
            select(AccountUser.id).where(
                AccountUser.account_id == account.id, AccountUser.user_id == row.user_id
            )
        )
        if member.first() is None:
            raise MCPAuthError("user no longer in the account")
        user = await session.get(User, row.user_id)
    if user is None:
        user = User(
            id=None,
            name=f"mcp:{row.name}",
            email=f"mcp+{row.id}@machine.invalid",
        )

    row.last_used_at = datetime.now(UTC)
    session.add(row)
    await session.flush()

    return MCPContext(
        user=user,
        account=account,
        scope=row.scope,  # type: ignore[arg-type]
        session=session,
        app_name=row.name,
        auth_kind="mcp_token",
    )


__all__ = [
    "MCPAuthError",
    "create_token",
    "list_tokens",
    "mint_token",
    "resolve_token",
    "revoke_token",
    "rotate_token",
    "update_token",
]
