"""Tool registration hub.

Each submodule defines tools as ``async def`` functions and exposes a
``register(mcp)`` callback that the server's :func:`build_server`
calls. Keeping registration explicit (rather than module-import side
effects) makes the surface auditable from one place.
"""

from __future__ import annotations

from fastmcp import FastMCP


def register_all(mcp: FastMCP) -> None:
    """Register every tool module on the server."""
    from app.mcp.tools.admin import register as register_admin
    from app.mcp.tools.appointments import register as register_appointments
    from app.mcp.tools.billing import register as register_billing
    from app.mcp.tools.campaigns import register as register_campaigns
    from app.mcp.tools.code_graph import register as register_code_graph
    from app.mcp.tools.companies import register as register_companies
    from app.mcp.tools.complaints import register as register_complaints
    from app.mcp.tools.contacts import register as register_contacts
    from app.mcp.tools.conversations import register as register_conversations
    from app.mcp.tools.crm import register as register_crm
    from app.mcp.tools.data_graph import register as register_data_graph
    from app.mcp.tools.health import register as register_health
    from app.mcp.tools.help import register as register_help
    from app.mcp.tools.instagram import register as register_instagram
    from app.mcp.tools.knowledge import register as register_knowledge
    from app.mcp.tools.knowledge_graph import register as register_knowledge_graph
    from app.mcp.tools.messages import register as register_messages
    from app.mcp.tools.meta import register as register_meta
    from app.mcp.tools.publishing import register as register_publishing

    register_health(mcp)
    register_help(mcp)
    register_conversations(mcp)
    register_messages(mcp)
    register_contacts(mcp)
    register_meta(mcp)
    register_instagram(mcp)
    register_appointments(mcp)
    register_publishing(mcp)
    register_campaigns(mcp)
    register_admin(mcp)
    register_crm(mcp)
    register_billing(mcp)
    register_companies(mcp)
    register_complaints(mcp)
    register_knowledge(mcp)
    register_knowledge_graph(mcp)
    register_code_graph(mcp)
    register_data_graph(mcp)


__all__ = ["register_all"]
