"""The Guardian's daily report (PLAN.vigilante.md, etapa 3a)."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.domains.guardian.service import run_report


async def guardian_report_task(ctx: dict[str, Any]) -> dict[str, Any]:
    if not get_settings().guardian_enabled:
        return {"skipped": "disabled"}
    async with get_session_factory()() as session:
        report = await run_report(session)
    return {"report": report.id, "status": report.status}


__all__ = ["guardian_report_task"]
