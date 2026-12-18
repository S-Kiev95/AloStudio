"""F12, the data graph: the rules that don't need a database (the queries
themselves were run against staging's data)."""

from __future__ import annotations

import pytest

from app.domains.data_graph import service
from app.mcp.scopes import tool_allowed_for_scope


def test_every_relation_joins_known_kinds_and_scopes_through_conversations():
    for rel in service.RELATIONS:
        assert rel.left in service.KINDS and rel.right in service.KINDS
        assert " AS l" in rel.sql and " AS r" in rel.sql
        # A relation that goes through a conversation is the one that can
        # leak another inbox's chats, so it must take the viewer's scope.
        assert ("{scope}" in rel.sql) == rel.scoped, rel


def test_the_scope_only_applies_to_a_viewer():
    rel = service.RELATIONS[0]
    assert "inbox_members" not in service._sql(rel.sql, None)
    scoped = service._sql(rel.sql, 7)
    assert "inbox_members" in scoped and "team_members" in scoped


def test_ids_are_checked():
    assert service._parse_id("contact", "12") == 12
    assert service._parse_id("ad", " 120210 ") == "120210"
    with pytest.raises(service.GraphError, match="unknown kind"):
        service._parse_id("invoice", 1)
    with pytest.raises(service.GraphError, match="numbers"):
        service._parse_id("product", "1; drop table")


@pytest.mark.asyncio
async def test_a_search_needs_something_to_search_by():
    with pytest.raises(service.GraphError, match="at least one"):
        await service.related_contacts(None, account_id=1, viewer=None, criteria=[])  # type: ignore[arg-type]


def test_the_tools_are_reads_and_registered():
    from fastmcp import FastMCP

    from app.mcp.tools.data_graph import register

    mcp = FastMCP("t")
    register(mcp)
    for name in ("show_relations", "list_related_contacts"):
        assert tool_allowed_for_scope(name, "read")
