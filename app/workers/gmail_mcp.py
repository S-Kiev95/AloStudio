"""Daily check of the Agent's Gmail connections (F24, gmail_mcp/service.py)."""

from __future__ import annotations

from typing import Any

from app.core.db import get_session_factory
from app.domains.gmail_mcp.service import check_links


async def check_gmail_links_task(ctx: dict[str, Any]) -> dict[str, Any]:
    async with get_session_factory()() as session:
        return await check_links(session)


__all__ = ["check_gmail_links_task"]
