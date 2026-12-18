"""F19, several knowledge bases: the rules that don't need a database (the
bases, their audience and the bot's choice were run against staging inside
a rolled-back transaction)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql
from sqlmodel import select

from app.domains.ai_agent import tools
from app.domains.ai_agent.gate import parse_config, validate_config
from app.domains.knowledge import service as ksvc
from app.domains.knowledge.models import KnowledgeDocument
from app.domains.knowledge.service import Viewer


def _sql(viewer: Viewer) -> str:
    stmt = select(KnowledgeDocument.id).where(*ksvc._visible(viewer))
    return str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def test_a_bot_reads_only_its_bases():
    assert "base_id" not in _sql(Viewer.for_customer(1, None))
    assert "knowledge_documents.base_id IN (2, 3)" in _sql(Viewer.for_customer(1, None, base_ids=(2, 3)))
    # No base chosen: nothing, not everything.
    assert "false" in _sql(Viewer.for_customer(1, None, base_ids=())).lower()
    # The bases narrow what the customer may read, they don't widen it.
    assert "knowledge_documents.customers = 'all'" in _sql(Viewer.for_customer(1, 9, base_ids=(2,)))


def test_the_bot_keeps_its_bases():
    # Bots made before the bases search them all.
    assert parse_config({}).knowledge_base_ids is None
    assert parse_config({"knowledge_base_ids": [3, 3, 5]}).knowledge_base_ids == (3, 5)
    assert parse_config({"knowledge_base_ids": []}).knowledge_base_ids == ()
    assert parse_config({"knowledge_base_ids": [True]}).knowledge_base_ids is None
    assert validate_config({})["knowledge_base_ids"] is None
    assert validate_config({"knowledge_base_ids": [3, 3, 5]})["knowledge_base_ids"] == [3, 5]
    assert validate_config({"knowledge_base_ids": []})["knowledge_base_ids"] == []
    for bad in ("3", [1, "2"], [True], list(range(101))):
        with pytest.raises(ValueError, match="knowledge_base_ids"):
            validate_config({"knowledge_base_ids": bad})


def test_the_same_audience_changes_no_document():
    same = ksvc._audience("all", "some", [7, 3], [1])
    assert same == ksvc._audience("all", "some", [3, 7], [1])
    assert same != ksvc._audience("all", "some", [3], [1])
    assert same != ksvc._audience("none", "some", [7, 3], [1])
    # The users and teams count only for «some».
    assert ksvc._audience("all", "all", [7], []) == ksvc._audience("all", "all", [], [])


@pytest.mark.asyncio
async def test_the_ai_searches_its_bots_bases(monkeypatch):
    seen: dict[str, Viewer] = {}

    async def fake_search(session, viewer, query, *, via):
        seen["viewer"] = viewer
        return {"results": []}

    monkeypatch.setattr("app.domains.knowledge_graph.service.search_linked_for_model", fake_search)
    monkeypatch.setattr(tools, "proved_contact_id", lambda conversation: 9)
    run = tools.ToolRun(
        conversation=SimpleNamespace(account_id=1),  # type: ignore[arg-type]
        config=parse_config({"knowledge_base_ids": [4]}),
        live=True,
        knowledge=True,
    )
    await tools._search_knowledge(None, run, {"query": "provoleta"})  # type: ignore[arg-type]
    assert seen["viewer"] == Viewer.for_customer(1, 9, base_ids=(4,))
