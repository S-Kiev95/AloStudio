"""MCP tools — complaints (reclamos) the AI took. A context acting as a
person (``user_scoped``: the panel's Agent, OAuth apps) sees what they see
in CRM → Reclamos: the administrators all of them, the others the ones of
their inboxes; an account's MCP token sees the whole account. Read only:
reviewing one is done in the panel."""

from __future__ import annotations

import re
from typing import Any

from fastmcp import FastMCP

from app.domains.complaints import service as complaints
from app.mcp.context import MCPContext, current_mcp_context
from app.mcp.permissions import requires

_CODE = re.compile(r"^\s*r?-?\s*0*(\d{1,9})\s*$", re.IGNORECASE)


def _who(ctx: MCPContext) -> int | None:
    return ctx.user.id if ctx.user_scoped else None


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="list_complaints")
    @requires("read")
    async def list_complaints(
        status: str | None = None,
        query: str | None = None,
        contact_id: int | None = None,
        page: int = 1,
    ) -> dict[str, Any]:
        """List the account's complaints (CRM → Reclamos), newest first, 25 a page.

        ``status``: ``open`` (new or in review), ``new``, ``in_review``,
        ``resolved``, ``not_pertinent`` or ``rejected_identity``. ``query``
        searches the name the customer gave, the subject, the datum they
        identified with and the number (``R-0007`` or ``7``). Each one says
        who they said they are, whether that matches their contact card
        (``identity``), the AI's view of whether it falls within the
        business's rules (``assessment``: likely, unlikely or unclear) and a
        person's review (``status``, ``identity_verified``, ``notes``)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        rows, total, by_status = await complaints.list_complaints(
            ctx.session,
            account_id=ctx.account.id,
            user_id=_who(ctx),
            status=status,
            q=query,
            contact_id=contact_id,
            page=max(1, page),
        )
        return {
            "complaints": await complaints.present_many(ctx.session, rows),
            "total": total,
            "by_status": by_status,
        }

    @mcp.tool(name="get_complaint")
    @requires("read")
    async def get_complaint(number: str) -> dict[str, Any]:
        """One complaint by its number (``R-0007`` or ``7``), with everything
        the customer said and its review."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        matched = _CODE.match(str(number))
        row = (
            await complaints.by_number(
                ctx.session,
                account_id=ctx.account.id,
                user_id=_who(ctx),
                number=int(matched.group(1)),
            )
            if matched
            else None
        )
        if row is None:
            raise ValueError(f"complaint {number} not found in this account")
        return (await complaints.present_many(ctx.session, [row]))[0]


__all__ = ["register"]
