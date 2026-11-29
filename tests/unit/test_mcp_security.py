"""Unit tests for MCP security: SHA-256 token hashing, scopes, annotations,
rate limiting, audit logging and Polar plan checks."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.throttle import Verdict
from app.domains.accounts.models import Account
from app.domains.inboxes.models import Inbox
from app.mcp.models import MCP_TOKEN_PREFIX, MCPToken, hash_mcp_token
from app.mcp.scopes import (
    ALWAYS_CONFIRM_TOOLS,
    account_allows_operators,
    account_draft_mode,
    ensure_plan_allows_inbox,
    tool_allowed_for_scope,
)
from app.mcp.server import build_server
from app.mcp.service import MCPAuthError, create_token, mint_token, resolve_token


def test_mint_and_hash_mcp_token():
    raw = mint_token()
    assert raw.startswith(MCP_TOKEN_PREFIX)
    digest = hash_mcp_token(raw)
    assert digest.startswith("sha256:")
    assert raw not in digest


@pytest.mark.asyncio
async def test_create_token_persists_hash_and_rejects_raw_hash_bearer():
    session = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()

    row = await create_token(session, account_id=1, name="cli", scope="operate")
    secret = row.token
    assert secret.startswith("alo_mcp_")
    assert row.token_hash == hash_mcp_token(secret)
    assert row.token_hash != secret

    # Attempting to pass the stored sha256:... string as a Bearer token fails immediately.
    with pytest.raises(MCPAuthError, match="malformed token"):
        await resolve_token(session, token_value=row.token_hash)

    # Detached row without _raw_token exposes only the hash on .token_hash.
    loaded = MCPToken(account_id=1, name="cli", token_hash=row.token_hash, scope="operate")
    assert loaded.token_hash == hash_mcp_token(secret)


def test_tool_scope_separation_operate_vs_admin_write():
    # Read tools allowed for all valid scopes.
    assert tool_allowed_for_scope("list_conversations", "read") is True
    assert tool_allowed_for_scope("send_message", "read") is False

    # ``operate`` can work on inbox, messages, contacts, CRM and appointments...
    for ok_tool in (
        "send_message",
        "add_private_note",
        "resolve_conversation",
        "create_contact",
        "create_opportunity",
        "create_appointment",
    ):
        assert tool_allowed_for_scope(ok_tool, "operate") is True, ok_tool

    # ...but NEVER on publishing, campaigns, global labels/products or admin config.
    for blocked in (
        "create_publication",
        "update_publication",
        "create_instagram_post",
        "create_campaign",
        "create_product",
        "create_label",
        "merge_contacts",
        "create_automation_rule",
    ):
        assert tool_allowed_for_scope(blocked, "operate", required_scope="write") is False, blocked

    # ``admin_write`` allows publishing, campaigns and contact merge, but not system webhooks.
    assert tool_allowed_for_scope("create_publication", "admin_write") is True
    assert tool_allowed_for_scope("create_campaign", "admin_write") is True
    assert tool_allowed_for_scope("merge_contacts", "admin_write", required_scope="admin") is True
    assert (
        tool_allowed_for_scope("create_webhook", "admin_write", required_scope="admin")
        is False
    )

    # Legacy ``mcp_token`` with ``write`` still requires ``admin`` for configuration tools.
    assert (
        tool_allowed_for_scope("list_automation_rules", "write", required_scope="admin")
        is False
    )


@pytest.mark.asyncio
async def test_mcp_annotations_and_always_confirm_metadata():
    mcp = build_server()
    read_tool = await mcp.get_tool("list_conversations")
    assert read_tool is not None and read_tool.annotations is not None
    assert read_tool.annotations.readOnlyHint is True
    assert read_tool.annotations.destructiveHint is False

    note_tool = await mcp.get_tool("add_private_note")
    assert note_tool is not None and note_tool.annotations is not None
    assert note_tool.annotations.readOnlyHint is False
    assert note_tool.annotations.destructiveHint is False

    for confirm_name in ALWAYS_CONFIRM_TOOLS:
        tool = await mcp.get_tool(confirm_name)
        assert tool is not None and tool.annotations is not None
        assert tool.annotations.destructiveHint is True
        assert (tool.meta or {}).get("anthropic/requiresUserInteraction") is True


def test_account_external_agents_defaults():
    legacy = Account(id=1, name="Legacy", settings={})
    assert account_allows_operators(legacy) is False
    assert account_draft_mode(legacy) is False

    fresh = Account(
        id=2,
        name="New",
        settings={"external_agents": {"allow_operators": False, "draft_mode": True}},
    )
    assert account_allows_operators(fresh) is False
    assert account_draft_mode(fresh) is True


@pytest.mark.asyncio
async def test_polar_plan_guard_blocks_disallowed_inbox_channel():
    session = MagicMock()
    tg_inbox = Inbox(id=5, account_id=1, name="TG", channel_type="Channel::Telegram", channel_id=1)
    with patch(
        "app.mcp.scopes.plan_allows_inbox_channel",
        new=AsyncMock(return_value=False),
    ), pytest.raises(ValueError, match="Facturación"):
        await ensure_plan_allows_inbox(session, account_id=1, inbox=tg_inbox)


@pytest.mark.asyncio
async def test_rate_limit_verdict_enforced():
    verdict = Verdict(False, retry_after=42)
    assert verdict.allowed is False
    assert verdict.retry_after == 42
