"""Per-call MCP context.

Each MCP tool invocation runs within a request-scoped context built by
:class:`AuthMiddleware`. The context carries:

  * The authenticated :class:`User` (the token's owner).
  * The :class:`Account` in scope (derived from the token's account
    binding for ``mcp_tokens`` rows; defaults to the user's primary
    account for legacy ``access_tokens``).
  * The permission scope (``read`` / ``write`` / ``admin``).
  * An ``AsyncSession`` bound to a fresh DB connection so the tool
    body works inside the listener-driven transaction patterns that
    the rest of the backend uses.

Tools read the context via :func:`current_mcp_context` (a ContextVar
shim). This sidesteps fastmcp's per-call kwargs propagation so each
tool stays a plain ``async def fn(...)`` instead of having to declare
a ``ctx: Context`` parameter.
"""

from __future__ import annotations

import asyncio
import contextvars
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.accounts.models import Account
from app.domains.users.models import User

Scope = Literal["read", "operate", "admin_write", "write", "admin"]
# ``panel``: the Agent chat in AloStudio's own panel. The person confirms
# each write there, so it is not an external assistant.
AuthKind = Literal["mcp_token", "oauth", "panel"]


@dataclass(slots=True)
class MCPContext:
    """The handful of fields each MCP tool needs.

    Tools never construct one directly — :class:`AuthMiddleware`
    builds it and binds it onto :data:`_ctx_var` for the duration of
    the call."""

    user: User
    account: Account
    scope: Scope
    session: AsyncSession
    app_name: str = "MCP"
    auth_kind: AuthKind = "mcp_token"
    # Acting as this person: tools see what their role sees in the
    # panel — an operator only the conversations of the inboxes (and
    # teams) they belong to. The agent chat and OAuth apps turn it on;
    # the account's MCP tokens leave it off and keep the whole account.
    user_scoped: bool = False


_ctx_var: contextvars.ContextVar[MCPContext | None] = contextvars.ContextVar(
    "mcp_context", default=None
)


def current_mcp_context() -> MCPContext:
    """Return the binding set by the auth middleware. Raises when
    called outside a tool body (defensive — shouldn't happen)."""
    ctx = _ctx_var.get()
    if ctx is None:
        raise RuntimeError(
            "MCP context not bound — tool body called outside the "
            "auth middleware"
        )
    return ctx


def bind_mcp_context(ctx: MCPContext) -> contextvars.Token:
    """Push ``ctx`` onto the contextvar; returns the reset token."""
    return _ctx_var.set(ctx)


def reset_mcp_context(token: contextvars.Token) -> None:
    _ctx_var.reset(token)


# ---------------------------------------------------------------------------
# Dates without an offset
# ---------------------------------------------------------------------------
# The tools' date arguments.
DATE_ARGUMENTS = frozenset(
    {"scheduled_for", "scheduled_at", "from", "to", "starts_at", "ends_at", "due_at"}
)


def localize_dates(arguments: dict[str, Any], zone_name: str | None) -> dict[str, Any]:
    """A date argument without an offset means the local time of whoever
    asked; the service would read it as UTC and post hours off."""
    zone = ZoneInfo(zone_name or "UTC")
    localized = dict(arguments)
    for key in DATE_ARGUMENTS:
        raw = localized.get(key)
        if not isinstance(raw, str):
            continue
        try:
            parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            localized[key] = parsed.replace(tzinfo=zone).isoformat()
    return localized


# ---------------------------------------------------------------------------
# Pooled session helper — keyed by (event_loop_id, database_url) so production
# workers reuse one connection pool across all /mcp calls while per-test
# asyncio loops in pytest never collide across closed loops.
# ---------------------------------------------------------------------------
_pools: dict[tuple[int, str], tuple[AsyncEngine, async_sessionmaker[AsyncSession]]] = {}


def _mcp_sessionmaker() -> async_sessionmaker[AsyncSession]:
    loop_id = id(asyncio.get_running_loop())
    db_url = get_settings().database_url
    key = (loop_id, db_url)
    entry = _pools.get(key)
    if entry is None:
        engine = create_async_engine(
            db_url,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
        )
        sm = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        _pools[key] = (engine, sm)
        return sm
    return entry[1]


async def dispose_mcp_engines() -> None:
    """Dispose pooled MCP engines created on the current event loop."""
    try:
        loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        return
    stale = [k for k in _pools if k[0] == loop_id]
    for key in stale:
        engine, _ = _pools.pop(key)
        await engine.dispose()


@asynccontextmanager
async def open_mcp_session():
    """Context manager yielding a pooled AsyncSession committed on
    successful exit, rolled back on exception."""
    sessionmaker = _mcp_sessionmaker()
    async with sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


__all__ = [
    "DATE_ARGUMENTS",
    "AuthKind",
    "MCPContext",
    "Scope",
    "bind_mcp_context",
    "current_mcp_context",
    "dispose_mcp_engines",
    "localize_dates",
    "open_mcp_session",
    "reset_mcp_context",
]
