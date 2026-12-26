"""The company's Gmail for the panel's Agent (F24, on trial).

An administrator connects it in Ajustes → Integraciones, choosing whether
the Agent only searches and reads or also drafts, labels and sends. From
then on the Agent has the ``gmail_…`` tools (``tools``), for everybody in the
account; they go to Google's own MCP server (``client``). Receiving mail in
the Bandeja is something else and stays on IMAP: Google's MCP doesn't say
when a mail arrives.

Only on the plan that includes it (``plan_allows_gmail_mcp``), and with a
Google OAuth client of its own (``GMAIL_MCP_CLIENT_ID`` and ``_SECRET``,
Ajustes → Instalación), created as one for an AI agent and with the redirect
``{APP_BASE_URL}/gmail/callback``.

Google's terms for agents ask that nothing read with the connection
outlives it, so disconnecting also deletes the Agent's chats that used it.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import delete
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.core.oauth_state import sign_oauth_state, verify_oauth_state
from app.core.throttle import allow_gmail_mcp
from app.domains.agent.models import AgentMessage, AgentThread
from app.domains.billing.service import plan_allows_gmail_mcp
from app.domains.gmail_mcp import client
from app.domains.gmail_mcp.client import GmailMcpError
from app.domains.gmail_mcp.models import ACCESS_READ, ACCESS_WRITE, GmailMcpLink
from app.domains.google_calendar import client as google

log = logging.getLogger(__name__)

CALLBACK_PATH = "/gmail/callback"
_FLOW = "gmail_mcp"
# The least Google lets each one do its work with.
SCOPES = {
    ACCESS_READ: "https://www.googleapis.com/auth/gmail.readonly",
    ACCESS_WRITE: "https://www.googleapis.com/auth/gmail.modify",
}
# How the Agent's tools for Gmail are called, all of them.
TOOL_PREFIX = "gmail_"
# What each call takes from Google's daily units; the rest take one.
_UNITS = {"search_threads": 10}
# How long a connection Google stopped accepting is kept, so connecting it
# again finds the chats where they were.
KEEP_REVOKED = timedelta(days=7)


def available() -> bool:
    return all(_credentials())


def _credentials() -> tuple[str, str]:
    settings = get_settings()
    return settings.gmail_mcp_client_id, settings.gmail_mcp_client_secret


async def allowed(session: AsyncSession, account_id: int) -> bool:
    """The installation has it and the account's plan includes it."""
    return available() and await plan_allows_gmail_mcp(session, account_id)


def _redirect_uri() -> str:
    return get_settings().app_base_url.rstrip("/") + CALLBACK_PATH


def authorize_url(*, account_id: int, user_id: int, access: str) -> str:
    query = {
        "client_id": _credentials()[0],
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "scope": f"openid email {SCOPES[access]}",
        # A refresh token every time, and the company's mailbox is often not
        # the Google account this browser has open.
        "access_type": "offline",
        "prompt": "consent select_account",
        "state": sign_oauth_state(account_id, flow=f"{_FLOW}:{user_id}:{access}"),
    }
    return f"{google.AUTHORIZE_URL}?{urlencode(query)}"


async def connect(
    session: AsyncSession, *, account_id: int, user_id: int, code: str, state: str
) -> None:
    """Keep the access ``user_id`` just gave. Raises ``ValueError(code)``."""
    try:
        payload = verify_oauth_state(state)
    except ChatwootHTTPException as exc:
        raise ValueError("state") from exc
    flow, _, access = str(payload.get("flow")).rpartition(":")
    if (
        payload.get("account_id") != account_id
        or flow != f"{_FLOW}:{user_id}"
        or access not in SCOPES
    ):
        raise ValueError("state")
    try:
        tokens = await google.exchange_code(code, _redirect_uri(), credentials=_credentials())
    except (google.GoogleError, httpx.HTTPError) as exc:
        log.warning("gmail_mcp.exchange_failed account_id=%s err=%s", account_id, exc)
        raise ValueError("exchange") from exc
    # Google's screen lets them leave the mail permission unticked.
    if SCOPES[access] not in tokens["scope"].split():
        raise ValueError("scope")
    if not tokens["refresh_token"]:
        raise ValueError("no_refresh_token")
    link = await session.get(GmailMcpLink, account_id)
    if link is None:
        link = GmailMcpLink(account_id=account_id)
    elif link.google_email != tokens["email"]:
        # Changing the mailbox forgets the chats of the one before: that is
        # disconnecting, which says so and asks first.
        await _give_back(session, account_id, tokens["email"], tokens["refresh_token"])
        raise ValueError("other_account")
    link.google_email = tokens["email"]
    link.refresh_token = tokens["refresh_token"]
    link.access = access
    link.connected_by_id = user_id
    link.revoked_at = None
    session.add(link)
    await session.flush()


async def status(session: AsyncSession, account_id: int) -> dict[str, Any]:
    link = await session.get(GmailMcpLink, account_id)
    return {
        "available": await allowed(session, account_id),
        "connected": link is not None,
        "email": link.google_email if link else None,
        "access": link.access if link else None,
        "problem": "revoked" if link and link.revoked_at else None,
    }


async def disconnect(session: AsyncSession, account_id: int) -> None:
    """Give the access back to Google and forget what was read with it."""
    link = await session.get(GmailMcpLink, account_id)
    if link is not None:
        await _give_back(session, account_id, link.google_email, link.refresh_token)
        await _forget(session, link)


async def _give_back(session: AsyncSession, account_id: int, email: str | None, token: str) -> None:
    """Google revokes the mailbox's whole permission, not one token: not
    while another account of the installation uses it."""
    shared = select(GmailMcpLink.account_id).where(
        GmailMcpLink.google_email == email, GmailMcpLink.account_id != account_id
    )
    if token and (await session.exec(shared)).first() is None:
        await google.revoke(token)


async def _forget(session: AsyncSession, link: GmailMcpLink) -> None:
    """The connection, and the Agent's chats that used it."""
    used = select(AgentMessage.thread_id).where(
        col(AgentMessage.tool_name).startswith(TOOL_PREFIX, autoescape=True)
    )
    await session.exec(
        delete(AgentThread).where(
            col(AgentThread.account_id) == link.account_id, col(AgentThread.id).in_(used)
        )
    )
    await session.delete(link)
    await session.flush()


async def _access_token(link: GmailMcpLink) -> str:
    """Raises ``GmailMcpError``; ``revoked`` stays written on the link."""
    try:
        # Empty when the app's secret changed: they connect it again.
        if link.refresh_token:
            return await google.access_token(link.refresh_token, credentials=_credentials())
    except google.GoogleError as exc:
        if exc.code != "revoked":
            raise GmailMcpError("down", str(exc)) from exc
    except httpx.HTTPError as exc:
        raise GmailMcpError("down", type(exc).__name__) from exc
    link.revoked_at = datetime.now(UTC)
    raise GmailMcpError("revoked")


class Mailbox:
    """An account's Gmail during one request of its Agent."""

    def __init__(self, link: GmailMcpLink, locale: str) -> None:
        self.link = link
        self._locale = locale
        self._token = ""

    async def call(
        self, tool: str, arguments: dict[str, Any], answer: dict[str, str] | None = None
    ) -> dict[str, Any]:
        """Run one of Google's tools. Raises ``GmailMcpError``, or
        ``NeedsApproval`` when Google asks the person first."""
        if not await allow_gmail_mcp(self.link.account_id, _UNITS.get(tool, 1)):
            raise GmailMcpError("quota")
        self._token = self._token or await _access_token(self.link)
        return await client.call_tool(
            self._token, tool, arguments, locale=self._locale, answer=answer
        )


async def check_links(session: AsyncSession) -> dict[str, int]:
    """Once a day: notice who took the access away from their Google account,
    and forget the connections that stayed like that for a week."""
    now = datetime.now(UTC)
    revoked = forgotten = 0
    for link in (await session.exec(select(GmailMcpLink))).all():
        if link.revoked_at is not None:
            if link.revoked_at < now - KEEP_REVOKED:
                await _forget(session, link)
                forgotten += 1
        elif available():
            try:
                await _access_token(link)
            except GmailMcpError:
                revoked += link.revoked_at is not None
    await session.commit()
    return {"revoked": revoked, "forgotten": forgotten}


__all__ = [
    "CALLBACK_PATH",
    "KEEP_REVOKED",
    "SCOPES",
    "TOOL_PREFIX",
    "Mailbox",
    "allowed",
    "authorize_url",
    "available",
    "check_links",
    "connect",
    "disconnect",
    "status",
]
