"""F12, the code graph: the MCP's ``code_graph_*`` tools.

Graphify (https://github.com/Graphify-Labs/graphify) builds a graph of
AloStudio's code with tree-sitter, no AI: ``graphify extract . --code-only``
writes ``graphify-out/graph.json``. These tools ask that graph through
Graphify's CLI, so the backend neither loads the ~35 MB graph in memory nor
depends on its library.

Super admin of the installation only: the graph shows how AloStudio is built
inside, and the accounts of customers hold MCP tokens too. For anyone else
the tool doesn't exist (it isn't listed either: ``app.mcp.server``).
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from app.core.config import get_settings
from app.domains.installation.deps import SUPER_ADMIN_TYPE
from app.mcp.context import current_mcp_context
from app.mcp.permissions import requires

CODE_GRAPH_PREFIX = "code_graph_"
_TIMEOUT_S = 60
_MAX_OUTPUT = 40_000
# The repo root: ``app/mcp/tools/code_graph.py`` → three levels up.
_REPO_ROOT = Path(__file__).resolve().parents[3]


def is_code_graph_tool(name: str) -> bool:
    return name.startswith(CODE_GRAPH_PREFIX)


def is_super_admin() -> bool:
    ctx = current_mcp_context()
    return ctx.user.type == SUPER_ADMIN_TYPE


def _graph_path() -> Path:
    path = Path(get_settings().code_graph_path)
    return path if path.is_absolute() else _REPO_ROOT / path


def _ensure_allowed() -> None:
    # Same message as an unknown tool, so its existence doesn't leak.
    if not is_super_admin():
        raise ValueError("Unknown tool")


def _value(text: str) -> str:
    """A name or question from the caller. One starting with ``-`` would
    reach the CLI as an option (``--graph /other/file``), so it is refused."""
    text = str(text).strip()
    if not text:
        raise ValueError("empty value")
    if text.startswith("-"):
        raise ValueError("a value can't start with '-'")
    return text


async def run_graphify(*args: str) -> str:
    """Run ``graphify <args> --graph <graph.json>`` and return its text."""
    _ensure_allowed()
    graph = _graph_path()
    if not graph.is_file():
        raise ValueError(
            "the code graph is not built yet: run `graphify extract . --code-only` "
            "in the repo"
        )
    env = {**os.environ, "GRAPHIFY_QUERY_LOG_DISABLE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        proc = await asyncio.create_subprocess_exec(
            get_settings().graphify_bin,
            *args,
            "--graph",
            str(graph),
            cwd=str(_REPO_ROOT),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except FileNotFoundError as exc:
        raise ValueError("graphify is not installed on this server") from exc
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=_TIMEOUT_S)
    except TimeoutError as exc:
        proc.kill()
        raise ValueError("the code graph took too long to answer") from exc
    text = out.decode("utf-8", errors="replace").strip()
    # 3: ambiguous name (the candidates are listed), 4: no match. Both are
    # answers the agent can act on, not failures.
    if proc.returncode not in (0, 3, 4):
        raise ValueError(text[-2000:] or f"graphify exited with {proc.returncode}")
    if len(text) > _MAX_OUTPUT:
        text = text[:_MAX_OUTPUT] + "\n… (cut)"
    return text or "(no answer)"


@requires("read")
async def code_graph_query(question: str, depth: int = 2, budget: int = 2000) -> dict[str, Any]:
    """Search AloStudio's code graph for a question in plain words
    ("how is an Instagram reply sent", "where are Meta catalog products
    synced") and return the matching functions, classes and files with
    their source file and line. Superadmin only."""
    depth = max(1, min(int(depth), 6))
    budget = max(200, min(int(budget), 8000))
    text = await run_graphify("query", _value(question), "--depth", str(depth), "--budget", str(budget))
    return {"answer": text}


@requires("read")
async def code_graph_explain(name: str) -> dict[str, Any]:
    """Explain one symbol or file of AloStudio's code (``human_agent_tag``,
    ``Message``, ``app/domains/instagram/sender.py``) and its 20 most
    connected neighbours. Superadmin only."""
    return {"answer": await run_graphify("explain", _value(name))}


@requires("read")
async def code_graph_where(name: str) -> dict[str, Any]:
    """Where a function or class is defined (file:line and the line).
    ``Class.method`` or ``file:NAME`` disambiguate. Superadmin only."""
    return {"answer": await run_graphify("def", _value(name))}


@requires("read")
async def code_graph_callers(name: str, depth: int = 1) -> dict[str, Any]:
    """Every place that calls a function (``depth`` 2 also shows the
    callers of those callers). Superadmin only."""
    depth = max(1, min(int(depth), 4))
    return {"answer": await run_graphify("callers", _value(name), "--depth", str(depth))}


@requires("read")
async def code_graph_path(source: str, target: str) -> dict[str, Any]:
    """The shortest chain of calls/imports between two symbols or files of
    AloStudio's code. Superadmin only."""
    return {"answer": await run_graphify("path", _value(source), _value(target), "--undirected")}


@requires("read")
async def code_graph_hubs(top: int = 15) -> dict[str, Any]:
    """The most connected parts of AloStudio's code (its architectural
    hubs): a starting map for an agent that doesn't know the codebase.
    Superadmin only."""
    top = max(1, min(int(top), 50))
    return {"answer": await run_graphify("god-nodes", "--top", str(top))}


TOOLS = (
    code_graph_query,
    code_graph_explain,
    code_graph_where,
    code_graph_callers,
    code_graph_path,
    code_graph_hubs,
)


def register(mcp: FastMCP) -> None:
    for fn in TOOLS:
        mcp.tool(fn)


__all__ = ["CODE_GRAPH_PREFIX", "TOOLS", "is_code_graph_tool", "register", "run_graphify"]
