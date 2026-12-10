"""Daily renewal of Instagram Login tokens (see token_refresh.py)."""

from __future__ import annotations

from typing import Any

from app.core.db import get_session_factory
from app.domains.instagram.token_refresh import refresh_expiring_tokens


async def refresh_instagram_tokens_task(ctx: dict[str, Any]) -> dict[str, Any]:
    async with get_session_factory()() as session:
        result = await refresh_expiring_tokens(session)
    return {"renewed": result.renewed, "failed": result.failed}


__all__ = ["refresh_instagram_tokens_task"]
