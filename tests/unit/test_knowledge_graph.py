"""F12, the knowledge graph: the rules that don't need a database (the
linking and the search were run against staging inside a rolled-back
transaction)."""

from __future__ import annotations

import pytest

from app.domains.knowledge.service import Viewer
from app.domains.knowledge_graph import service as kg
from app.mcp.scopes import tool_allowed_for_scope


def test_products_are_matched_as_whole_words_without_accents_or_case():
    sql = str(kg._RELINK)
    # Accent- and case-blind, like the search.
    assert sql.count("alo_search_text(") >= 4
    # Whole words: «excel» must not match «Excelente».
    assert "(^|[^[:alnum:]])" in sql and "($|[^[:alnum:]])" in sql
    # The name without its parenthesis («Curso de Excel (prueba)»), and the SKU.
    assert r"\s*\([^)]*\)" in sql and "p.sku" in sql
    # Only ready documents, only the account.
    assert "d.status = 'ready'" in sql and "p.account_id = :a" in sql


def test_short_names_are_not_matched():
    assert kg.MIN_TERM >= 4


@pytest.mark.asyncio
async def test_nothing_found_brings_nothing():
    viewer = Viewer(account_id=1, is_admin=True)
    assert await kg.expand(None, viewer, []) == {"products": [], "related": []}  # type: ignore[arg-type]


def test_the_tool_is_a_read_and_registers():
    from fastmcp import FastMCP

    from app.mcp.tools.knowledge_graph import register

    register(FastMCP("t"))
    assert tool_allowed_for_scope("search_knowledge_linked", "read")
