"""Unit tests for Stage 2 MCP tools (billing, companies, lifecycle, origin,
closing notes, macros without user_id, draft_message, get_working_hours)."""

from __future__ import annotations

import pytest

from app.domains.accounts.models import Account
from app.domains.conversations.models import Message
from app.domains.conversations.presenters import present_message
from app.domains.users.models import User
from app.mcp.context import MCPContext
from app.mcp.scopes import is_read_tool, tool_allowed_for_scope
from app.mcp.server import build_server
from app.mcp.tools.messages import mcp_via_attributes


@pytest.mark.asyncio
async def test_all_stage2_tools_registered_with_expected_scopes():
    mcp = build_server()
    expected_read = (
        "get_receivables_summary",
        "list_receivables",
        "get_contact_statement",
        "get_opportunity_billing",
        "list_payments",
        "preview_payment",
        "list_companies",
        "show_company",
        "list_contact_stages",
        "get_contact_stage",
        "get_contact_origin",
        "get_working_hours",
    )
    for name in expected_read:
        tool = await mcp.get_tool(name)
        assert tool is not None, name
        assert is_read_tool(name) is True, name
        assert tool_allowed_for_scope(name, "read") is True, name

    expected_operate = (
        "set_opportunity_billing",
        "create_payment",
        "create_company",
        "update_company",
        "set_contact_company",
        "set_contact_stage",
        "set_contact_origin",
        "draft_message",
    )
    for name in expected_operate:
        tool = await mcp.get_tool(name)
        assert tool is not None, name
        assert tool_allowed_for_scope(name, "operate") is True, name
        assert tool_allowed_for_scope(name, "read") is False, name

    assert await mcp.get_tool("delete_company") is not None
    assert tool_allowed_for_scope("delete_company", "operate") is False
    assert tool_allowed_for_scope("delete_company", "admin") is True


def test_mcp_via_attributes_and_message_presenter():
    ctx = MCPContext(
        user=User(id=5, name="Yamila", display_name="Yamila P."),
        account=Account(id=1, name="Instituto"),
        scope="operate",
        session=None,  # type: ignore[arg-type]
        app_name="Claude",
        auth_kind="oauth",
    )
    attrs = mcp_via_attributes(ctx)
    assert attrs == {"via": "mcp", "app_name": "Claude", "sender_name": "Yamila P."}

    mcp_msg = Message(
        id=10,
        account_id=1,
        inbox_id=2,
        conversation_id=3,
        content="Hola, te confirmo el horario.",
        message_type=1,
        additional_attributes=attrs,
    )
    presented = present_message(mcp_msg)
    assert presented["additional_attributes"] == attrs

    normal_msg = Message(
        id=11,
        account_id=1,
        inbox_id=2,
        conversation_id=3,
        content="Mensaje desde el panel",
        message_type=1,
        additional_attributes={},
    )
    assert "additional_attributes" not in present_message(normal_msg)
