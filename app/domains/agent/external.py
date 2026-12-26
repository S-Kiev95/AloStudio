"""Tools the Agent takes from somebody else's MCP server (F24).

AloStudio's own come from its MCP server (``service._tool_catalog``) and are
the same for everybody with a role. These depend on the account: what it
connected, what its plan covers. Each service declares its own (today Gmail,
``gmail_mcp.tools``); the Agent offers them to the model next to the rest,
runs the reads, and holds the writes for the person's yes like any other.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from sqlmodel.ext.asyncio.session import AsyncSession

    from app.core.deps import AccountContext


class NeedsApproval(Exception):
    """The service asks the person itself before it runs the call.

    ``approval`` is what the card shows: its ``message`` (Markdown), its
    ``question`` and the ``options`` (``value`` and ``label``); and the
    ``state`` that goes back with the chosen one. The model never sees it."""

    def __init__(self, approval: dict[str, Any]) -> None:
        super().__init__("the service asks the person first")
        self.approval = approval


@dataclass(frozen=True, slots=True)
class ExternalTool:
    name: str
    description: str
    parameters: dict[str, Any]
    # The arguments and, once the person answered the service's question,
    # its ``state`` and their ``choice``.
    run: Callable[[dict[str, Any], dict[str, str] | None], Awaitable[dict[str, Any]]]
    # Only a write has it: checks the arguments before the person sees them
    # and returns the ones the card shows and ``run`` takes.
    prepare: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None

    def spec(self) -> dict[str, Any]:
        """The tool as an OpenAI function."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ExternalTools(NamedTuple):
    tools: dict[str, ExternalTool]
    # Lines for the Agent's rules, only while it has these tools.
    rules: list[str]


async def external_tools(session: AsyncSession, ctx: AccountContext) -> ExternalTools:
    from app.domains.gmail_mcp.tools import gmail_tools

    return await gmail_tools(session, ctx)


__all__ = ["ExternalTool", "ExternalTools", "NeedsApproval", "external_tools"]
