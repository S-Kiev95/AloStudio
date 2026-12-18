"""The account's data graph over MCP (F12).

``show_relations`` gives a node and what's around it; ``list_related_contacts``
the contacts tied to all the nodes given («who asked about this course and
came from this campaign»). A context acting as a person (``user_scoped``)
sees the conversations of that person's inboxes, unless they administer the
account; an account MCP token sees the whole account, like every other tool.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from app.domains.conversations.permission import is_administrator
from app.domains.data_graph import service
from app.mcp.context import MCPContext, current_mcp_context
from app.mcp.permissions import requires

_KIND = Annotated[
    str,
    Field(
        description="contact, conversation, product, campaign, ad, agent, opportunity, "
        "appointment, company, label or post."
    ),
]


async def _viewer(ctx: MCPContext) -> int | None:
    assert ctx.account.id is not None
    if not ctx.user_scoped or ctx.user.id is None:
        return None
    if await is_administrator(ctx.session, account_id=ctx.account.id, user_id=ctx.user.id):
        return None
    return ctx.user.id


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="show_relations")
    @requires("read")
    async def show_relations(
        kind: _KIND,
        id: Annotated[str, Field(description="The node's id (an ad's is Meta's id).")],
        depth: Annotated[int, Field(ge=1, le=2, description="Hops around the node (1-2).")] = 1,
    ) -> dict[str, Any]:
        """How one thing in the account is related to the rest: a contact's
        conversations, opportunities, appointments, company and the ad that
        brought them; a product's conversations where it was shown or ordered,
        its opportunities, appointments and Instagram posts; a campaign's or
        ad's conversations; an agent's assigned conversations… Returns nodes
        (``kind:id``, label, detail) and edges (source, target, relation)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        try:
            graph = await service.neighbors(
                ctx.session,
                account_id=ctx.account.id,
                viewer=await _viewer(ctx),
                kind=kind,
                ident=id,
                depth=depth,
            )
        except service.GraphError as exc:
            raise ValueError(str(exc)) from exc
        return graph.as_dict()

    @mcp.tool(name="list_related_contacts")
    @requires("read")
    async def list_related_contacts(
        product_id: int | None = None,
        campaign_id: int | None = None,
        ad_id: str | None = None,
        label_id: int | None = None,
        agent_id: int | None = None,
        company_id: int | None = None,
        post_id: int | None = None,
    ) -> dict[str, Any]:
        """Contacts related to ALL the given things, at most two hops away:
        e.g. product_id + campaign_id = who was shown or ordered that product,
        or has an opportunity or appointment for it, AND wrote in a
        conversation of that campaign. Give at least one."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        criteria = [
            (kind, value)
            for kind, value in (
                ("product", product_id),
                ("campaign", campaign_id),
                ("ad", ad_id),
                ("label", label_id),
                ("agent", agent_id),
                ("company", company_id),
                ("post", post_id),
            )
            if value not in (None, "")
        ]
        try:
            contacts = await service.related_contacts(
                ctx.session,
                account_id=ctx.account.id,
                viewer=await _viewer(ctx),
                criteria=criteria,
            )
        except service.GraphError as exc:
            raise ValueError(str(exc)) from exc
        return {"contacts": contacts, "count": len(contacts)}


__all__ = ["register"]
