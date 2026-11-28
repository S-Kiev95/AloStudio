"""Unit tests for the MCP UI help tool and manual resource."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domains.accounts.models import Account
from app.domains.users.models import (
    ACCOUNT_USER_ROLE_ADMINISTRATOR,
    ACCOUNT_USER_ROLE_AGENT,
    AccountUser,
    User,
)
from app.mcp.context import MCPContext, bind_mcp_context, reset_mcp_context
from app.mcp.server import build_server
from app.mcp.tools.help import rank_help_sections, render_manual


def test_rank_help_sections_finds_new_and_existing_topics():
    cobranzas = rank_help_sections("como registro un pago o veo cuotas vencidas")
    assert any(s.title == "Cobranzas" for s in cobranzas)

    oauth = rank_help_sections("como conecto claude o chatgpt por mcp")
    assert any("Conectar asistentes externos" in s.title for s in oauth)

    billing = rank_help_sections("donde cambio mi plan o actualizo la tarjeta")
    assert any(s.title == "Facturación y planes" for s in billing)


def test_render_manual_respects_operator_admin_visibility():
    admin_md = render_manual(account_id=7, is_admin=True)
    assert "/accounts/7/settings/mcp_tokens" in admin_md
    assert "/accounts/7/collections" in admin_md

    operator_md = render_manual(account_id=7, is_admin=False)
    assert "/accounts/7/settings/mcp_tokens" not in operator_md
    assert "solo administradores" in operator_md
    assert "/accounts/7/collections" in operator_md
    assert "/accounts/7/settings/oauth_apps" in operator_md


@pytest.mark.asyncio
async def test_search_alostudio_help_tool_returns_urls_by_role():
    mcp = build_server()
    tool = await mcp.get_tool("search_alostudio_help")
    assert tool is not None

    # Operator gets direct URLs for non-admin screens and no URL for admin-only screens.
    session = MagicMock()
    exec_res = MagicMock()
    exec_res.first.return_value = AccountUser(
        account_id=42, user_id=9, role=ACCOUNT_USER_ROLE_AGENT
    )
    session.exec = AsyncMock(return_value=exec_res)

    ctx = MCPContext(
        user=User(id=9, name="Sofía", email="sofia@example.com"),
        account=Account(id=42, name="Demo"),
        scope="read",
        session=session,
    )
    tok = bind_mcp_context(ctx)
    try:
        res = await tool.fn(question="donde conecto mi agente o creo tokens mcp")
    finally:
        reset_mcp_context(tok)

    assert res["account_id"] == 42
    assert res["user_role"] == "operator"
    assert res["known"] is True
    screens = {s["key"]: s for sec in res["sections"] for s in sec["screens"]}
    assert screens["ajustes_oauth"]["can_open"] is True
    assert screens["ajustes_oauth"]["url"].endswith("/accounts/42/settings/oauth_apps")
    assert screens["ajustes_mcp"]["can_open"] is False
    assert "url" not in screens["ajustes_mcp"]

    # Admin gets direct URLs for admin screens too.
    exec_res.first.return_value = AccountUser(
        account_id=42, user_id=1, role=ACCOUNT_USER_ROLE_ADMINISTRATOR
    )
    tok = bind_mcp_context(ctx)
    try:
        admin_res = await tool.fn(question="donde creo tokens mcp")
    finally:
        reset_mcp_context(tok)
    admin_screens = {s["key"]: s for sec in admin_res["sections"] for s in sec["screens"]}
    assert admin_screens["ajustes_mcp"]["can_open"] is True
    assert admin_screens["ajustes_mcp"]["url"].endswith("/accounts/42/settings/mcp_tokens")
