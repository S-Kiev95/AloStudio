"""Daily look at the people each plan is charged for (billing/extra_users.py)."""

from __future__ import annotations

from typing import Any

from app.core.db import get_session_factory
from app.domains.billing.extra_users import lower_all_extra_users


async def lower_extra_users_task(ctx: dict[str, Any]) -> dict[str, int]:
    async with get_session_factory()() as session:
        return await lower_all_extra_users(session)


__all__ = ["lower_extra_users_task"]
