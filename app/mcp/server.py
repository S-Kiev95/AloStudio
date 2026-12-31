"""FastMCP server — entry point for AI agents.

The actual tools live in submodules (``tools/conversations.py`` etc.).
This module wires the FastMCP instance + the auth middleware + the
session-binding lifespan.

Two transports supported out of the box:

  * **stdio** — for Claude Desktop / local agent dev.
    ``python -m app.mcp stdio``
  * **HTTP**  — for remote agents.
    ``python -m app.mcp http --host 0.0.0.0 --port 8765``

Auth: agents pass ``Authorization: Bearer <mcp_token>``. The token
must exist in ``mcp_tokens`` and resolve to a live Account. The
resolved :class:`MCPContext` is bound onto the contextvar
(:func:`bind_mcp_context`) so each tool body reads it via
:func:`current_mcp_context` without polluting its signature.

For tests, instantiate the FastMCP server in-process and use the
``Client(mcp)`` shortcut — the in-memory transport bypasses HTTP
entirely. Tests inject a context via :func:`bind_test_context`.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.tools.base import ToolResult

from app.core.throttle import (
    MCP_RUNNING_SECONDS,
    allow_mcp_call,
    claim_mcp_call,
    settle_mcp_call,
)
from app.domains.forecasts.series import account_timezone
from app.mcp.audit import record_mcp_audit
from app.mcp.context import (
    DATE_ARGUMENTS,
    bind_mcp_context,
    localize_dates,
    open_mcp_session,
    reset_mcp_context,
)
from app.mcp.permissions import MCPPermissionError
from app.mcp.scopes import (
    apply_tool_annotations,
    is_adding_tool,
    is_write_tool,
    required_scope_for_tool,
    tool_allowed_for_scope,
)
from app.mcp.service import MCPAuthError, resolve_token
from app.mcp.tools.code_graph import is_code_graph_tool, is_super_admin

log = logging.getLogger(__name__)

INSTRUCTIONS = """\
AloStudio MCP server — customer messaging (WhatsApp, Instagram, Facebook,
Telegram, Email, SMS, Web Widget), CRM (contacts, companies, opportunities,
tasks, receivables/billing, appointments, products) and social publishing.

Guidelines for external assistants:
1. Call ``whoami`` first when unsure which account, user or permission scope
   (``read``, ``operate``, ``admin_write`` / ``write``, ``admin``) is active.
2. When the user asks how to use AloStudio, where a setting lives, or wants a
   direct link into the web panel, call ``search_alostudio_help`` (or read the
   ``alostudio://help/manual`` resource). Never invent menu names or URLs.
3. Confirm with the human before sending external messages, launching
   campaigns, sending paid WhatsApp templates, publishing to social networks,
   or merging contacts. Note that WhatsApp only allows free-form replies within
   24 hours of the customer's last message; outside that window use an approved
   template (``send_whatsapp_template``).
4. A date without an offset (``2027-01-05T18:00:00``) is read in the account's
   own time zone.
5. On YouTube a person approves every video: a post with a YouTube channel
   stays a draft until an account administrator reviews and schedules it in
   AloStudio. What YouTube returns (channel, links, comments, figures) is not
   available to assistants.
6. The same create, send, post or reply call with the same arguments is done
   once. Repeated within 10 minutes it does nothing and gives the first answer
   back, with ``repeated_call``. So retrying after a cut connection is safe; to
   do it twice on purpose, change its arguments.
7. To hear when something happens instead of asking again and again, use a
   webhook: an administrator adds it in AloStudio (Ajustes → Webhooks).
   ``create_webhook`` works only with an ``admin`` token.
"""

_REPEATED = (
    "This exact call was already done: this is its first answer and nothing was done "
    "again. Don't repeat it; to do it once more on purpose, change its arguments."
)


# ---------------------------------------------------------------------------
# Auth middleware — binds MCPContext to the contextvar for each call.
# ---------------------------------------------------------------------------
class AuthMiddleware(Middleware):
    """Resolve the bearer token + bind the context.

    For tools and resources we open a session and resolve the token. Other
    method types (initialize, ping) skip auth so the handshake works before
    the client knows it needs to authenticate.
    """

    async def _with_auth(self, context: MiddlewareContext[Any], call_next, *, hide_code_graph=False):
        async with open_mcp_session() as session:
            token = _extract_token(context)
            ctx = await resolve_token(session, token_value=token)
            ctx.session = session
            cv_token = bind_mcp_context(ctx)
            try:
                result = await call_next(context)
                # F12: the code graph is for the installation's super admin.
                if hide_code_graph and not is_super_admin():
                    result = [t for t in result if not is_code_graph_tool(t.name)]
                return result
            finally:
                reset_mcp_context(cv_token)

    async def on_call_tool(
        self, context: MiddlewareContext[Any], call_next
    ):
        tool_name = str(getattr(context.message, "name", None) or "unknown")
        async with open_mcp_session() as session:
            token = _extract_token(context)
            ctx = await resolve_token(session, token_value=token)
            ctx.session = session

            if ctx.account.id is not None:
                verdict = await allow_mcp_call(
                    ctx.account.id,
                    token,
                    is_write=is_write_tool(tool_name),
                )
                if not verdict.allowed:
                    msg = (
                        f"rate limit exceeded for {tool_name!r}; "
                        f"retry after {verdict.retry_after}s"
                    )
                    await record_mcp_audit(
                        account_id=ctx.account.id,
                        user_id=ctx.user.id,
                        auth_kind=ctx.auth_kind,
                        app_name=ctx.app_name,
                        tool_name=tool_name,
                        status="rate_limited",
                        error_message=msg,
                    )
                    raise ValueError(msg)

            if not tool_allowed_for_scope(tool_name, ctx.scope):
                req = required_scope_for_tool(tool_name)
                msg = f"tool {tool_name!r} requires {req!r} scope; token has {ctx.scope!r}"
                await record_mcp_audit(
                    account_id=ctx.account.id,
                    user_id=ctx.user.id,
                    auth_kind=ctx.auth_kind,
                    app_name=ctx.app_name,
                    tool_name=tool_name,
                    status="denied",
                    error_message=msg,
                )
                raise MCPPermissionError(msg)

            adding = is_adding_tool(tool_name)
            call_key = _call_key(token, tool_name, context.message.arguments)
            answer = await claim_mcp_call(call_key) if adding else None
            if answer is not None:
                await record_mcp_audit(
                    account_id=ctx.account.id,
                    user_id=ctx.user.id,
                    auth_kind=ctx.auth_kind,
                    app_name=ctx.app_name,
                    tool_name=tool_name,
                    status="repeated",
                )
                if not answer:
                    raise ValueError(
                        f"the same {tool_name!r} call is still running or was cut short: "
                        "check whether it was done before asking again "
                        f"(possible in {MCP_RUNNING_SECONDS}s)"
                    )
                return ToolResult(
                    structured_content={**json.loads(answer), "repeated_call": _REPEATED}
                )

            cv_token = bind_mcp_context(ctx)
            try:
                arguments = context.message.arguments or {}
                if not DATE_ARGUMENTS.isdisjoint(arguments):
                    zone = await account_timezone(session, ctx.account)
                    message = context.message.model_copy(
                        update={"arguments": localize_dates(arguments, zone)}
                    )
                    context = context.copy(message=message)
                try:
                    result = await call_next(context)
                except Exception:
                    if adding:  # not done: it can be asked for again
                        await settle_mcp_call(call_key, None)
                    raise
            except MCPPermissionError as exc:
                await record_mcp_audit(
                    account_id=ctx.account.id,
                    user_id=ctx.user.id,
                    auth_kind=ctx.auth_kind,
                    app_name=ctx.app_name,
                    tool_name=tool_name,
                    status="denied",
                    error_message=str(exc),
                )
                raise
            except Exception as exc:
                status_label = "denied" if "scope" in str(exc) else "error"
                await record_mcp_audit(
                    account_id=ctx.account.id,
                    user_id=ctx.user.id,
                    auth_kind=ctx.auth_kind,
                    app_name=ctx.app_name,
                    tool_name=tool_name,
                    status=status_label,
                    error_message=str(exc),
                )
                raise
            finally:
                reset_mcp_context(cv_token)

        is_err = bool(getattr(result, "is_error", False))
        if adding:
            first = result.structured_content or {}
            # A message that failed, or that waits as a draft, was not sent.
            unsent = tool_name.startswith("send_") and first.get("status") in ("failed", "draft")
            await settle_mcp_call(call_key, None if is_err or unsent else json.dumps(first))
        await record_mcp_audit(
            account_id=ctx.account.id,
            user_id=ctx.user.id,
            auth_kind=ctx.auth_kind,
            app_name=ctx.app_name,
            tool_name=tool_name,
            status="error" if is_err else "ok",
        )
        return result

    async def on_list_tools(
        self, context: MiddlewareContext[Any], call_next
    ):
        # Listing tools is also auth-gated so unauthenticated clients
        # can't discover the surface.
        return await self._with_auth(context, call_next, hide_code_graph=True)

    async def on_list_resources(
        self, context: MiddlewareContext[Any], call_next
    ):
        return await self._with_auth(context, call_next)

    async def on_read_resource(
        self, context: MiddlewareContext[Any], call_next
    ):
        return await self._with_auth(context, call_next)


def _call_key(token: str, tool_name: str, arguments: dict[str, Any] | None) -> str:
    """What makes two calls the same one: who asks, for what and with what."""
    call = json.dumps([token, tool_name, arguments or {}], sort_keys=True, default=str)
    return hashlib.sha256(call.encode()).hexdigest()


def _extract_token(context: MiddlewareContext[Any]) -> str:
    """Pull the Bearer token from the MCP request context.

    fastmcp 3.x exposes HTTP headers via :func:`get_http_headers` from
    its dependencies module — that's the supported way to read inbound
    headers. ``include_all=True`` is required because ``authorization``
    is stripped from the default view (fastmcp considers it a
    forwarding-sensitive header). For stdio transport there's no HTTP
    request and the helper returns ``{}``, so we fall back to the
    ``MCP_BEARER_TOKEN`` env var.
    """
    import os

    # HTTP transport — read headers via the supported fastmcp helper
    # (the older ``context.fastmcp_context.request_context.headers`` path
    # disappeared in fastmcp 3.x).
    try:
        from fastmcp.server.dependencies import get_http_headers

        headers = get_http_headers(include_all=True)
    except Exception:  # noqa: BLE001 — never raise from auth path
        headers = {}
    auth = headers.get("authorization") or headers.get("Authorization")
    if auth and auth.lower().startswith("bearer "):
        return auth[7:].strip()

    # stdio fallback — env var.
    env_token = os.environ.get("MCP_BEARER_TOKEN")
    if env_token:
        return env_token

    raise MCPAuthError("missing bearer token")


# ---------------------------------------------------------------------------
# FastMCP instance
# ---------------------------------------------------------------------------
def build_server() -> FastMCP:
    """Build the FastMCP instance with auth middleware + tool
    registrations. Called by the entry point + by tests."""
    mcp = FastMCP(
        name="AloStudio",
        instructions=INSTRUCTIONS,
        middleware=[AuthMiddleware()],
    )
    # Register tool modules (each calls ``mcp.add_tool(...)`` for its
    # tools so the order + grouping stays explicit at the module level).
    from app.mcp.tools import register_all

    register_all(mcp)
    apply_tool_annotations(mcp)
    return mcp


__all__ = ["INSTRUCTIONS", "AuthMiddleware", "build_server"]
