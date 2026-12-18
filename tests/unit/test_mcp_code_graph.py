"""F12: the MCP's ``code_graph_*`` tools (Graphify's code graph, super admin only)."""

from __future__ import annotations

import json
import shutil
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.domains.accounts.models import Account
from app.domains.users.models import User
from app.mcp.context import MCPContext, bind_mcp_context, reset_mcp_context
from app.mcp.scopes import is_read_tool
from app.mcp.server import AuthMiddleware, build_server
from app.mcp.tools import code_graph
from app.mcp.tools.code_graph import TOOLS, is_code_graph_tool


def _ctx(user_type: str | None) -> MCPContext:
    return MCPContext(
        user=User(id=1, name="Ana", email="ana@example.com", type=user_type),
        account=Account(id=7, name="Demo"),
        scope="read",
        session=MagicMock(),
    )


@pytest.fixture
def tiny_graph(tmp_path, monkeypatch):
    """A two-node graph Graphify can read, pointed at by the settings."""
    graph = {
        "directed": True,
        "multigraph": False,
        "graph": {"schema_version": 1},
        "nodes": [
            {
                "id": "sender_send_reply",
                "label": "send_reply()",
                "norm_label": "send_reply()",
                "file_type": "code",
                "source_file": "app/sender.py",
                "source_location": "L10",
                "community": 0,
            },
            {
                "id": "sender_human_tag",
                "label": "human_tag()",
                "norm_label": "human_tag()",
                "file_type": "code",
                "source_file": "app/sender.py",
                "source_location": "L30",
                "community": 0,
            },
        ],
        "links": [
            {
                "source": "sender_send_reply",
                "target": "sender_human_tag",
                "relation": "calls",
                "confidence": "EXTRACTED",
                "source_file": "app/sender.py",
                "source_location": "L12",
                "weight": 1.0,
            }
        ],
        "hyperedges": [],
    }
    path = tmp_path / "graph.json"
    path.write_text(json.dumps(graph), encoding="utf-8")
    monkeypatch.setattr(
        code_graph,
        "get_settings",
        lambda: SimpleNamespace(code_graph_path=str(path), graphify_bin="graphify"),
    )
    return path


def test_code_graph_tools_count_as_reads():
    for fn in TOOLS:
        assert is_code_graph_tool(fn.__name__)
        assert is_read_tool(fn.__name__)


@pytest.mark.asyncio
async def test_non_super_admin_gets_unknown_tool():
    tok = bind_mcp_context(_ctx(None))
    try:
        with pytest.raises(ValueError, match="Unknown tool"):
            await code_graph.code_graph_where("anything")
    finally:
        reset_mcp_context(tok)


@pytest.mark.asyncio
async def test_missing_graph_says_how_to_build_it(tmp_path, monkeypatch):
    monkeypatch.setattr(
        code_graph,
        "get_settings",
        lambda: SimpleNamespace(code_graph_path=str(tmp_path / "nope.json"), graphify_bin="graphify"),
    )
    tok = bind_mcp_context(_ctx("SuperAdmin"))
    try:
        with pytest.raises(ValueError, match="graphify extract"):
            await code_graph.code_graph_hubs()
    finally:
        reset_mcp_context(tok)


@pytest.mark.asyncio
async def test_missing_cli_is_a_clear_error(tiny_graph, monkeypatch):
    monkeypatch.setattr(
        code_graph,
        "get_settings",
        lambda: SimpleNamespace(code_graph_path=str(tiny_graph), graphify_bin="no-such-graphify-bin"),
    )
    tok = bind_mcp_context(_ctx("SuperAdmin"))
    try:
        with pytest.raises(ValueError, match="not installed"):
            await code_graph.code_graph_where("send_reply")
    finally:
        reset_mcp_context(tok)


@pytest.mark.asyncio
@pytest.mark.skipif(shutil.which("graphify") is None, reason="graphify CLI not installed")
async def test_super_admin_queries_the_graph(tiny_graph):
    tok = bind_mcp_context(_ctx("SuperAdmin"))
    try:
        where = await code_graph.code_graph_where("send_reply")
        callers = await code_graph.code_graph_callers("human_tag")
    finally:
        reset_mcp_context(tok)
    assert "app/sender.py:10" in where["answer"]
    assert "send_reply" in callers["answer"]


@pytest.mark.asyncio
async def test_tool_list_hides_code_graph_from_others(monkeypatch):
    names = [SimpleNamespace(name="whoami"), SimpleNamespace(name="code_graph_query")]

    async def call_next(_context):
        return list(names)

    async def fake_resolve(_session, token_value):
        return _ctx(user_type)

    class _Session:
        async def __aenter__(self):
            return MagicMock()

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr("app.mcp.server.open_mcp_session", lambda: _Session())
    monkeypatch.setattr("app.mcp.server.resolve_token", fake_resolve)
    monkeypatch.setattr("app.mcp.server._extract_token", lambda _c: "tok")
    middleware = AuthMiddleware()

    user_type = None
    listed = await middleware.on_list_tools(MagicMock(), call_next)
    assert [t.name for t in listed] == ["whoami"]

    user_type = "SuperAdmin"
    listed = await middleware.on_list_tools(MagicMock(), call_next)
    assert [t.name for t in listed] == ["whoami", "code_graph_query"]


@pytest.mark.asyncio
async def test_server_registers_the_tools():
    tools = await build_server().list_tools(run_middleware=False)
    assert {fn.__name__ for fn in TOOLS} <= {t.name for t in tools}


@pytest.mark.asyncio
async def test_values_starting_with_a_dash_are_refused(tiny_graph):
    tok = bind_mcp_context(_ctx("SuperAdmin"))
    try:
        with pytest.raises(ValueError, match="can't start with"):
            await code_graph.code_graph_explain("--graph")
        with pytest.raises(ValueError, match="can't start with"):
            await code_graph.code_graph_path("send_reply", "-x")
        with pytest.raises(ValueError, match="empty"):
            await code_graph.code_graph_query("  ")
    finally:
        reset_mcp_context(tok)
