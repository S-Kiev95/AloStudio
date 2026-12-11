"""The Guardian's daily report (PLAN.vigilante.md, etapa 3a)."""

from __future__ import annotations

from typing import Any

from sqlmodel import select

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.domains.guardian import actions
from app.domains.guardian.models import ACTION_RUNNING, GuardianAction
from app.domains.guardian.service import run_report, send_to_telegram
from app.domains.guardian.telegram import handle_updates, send_text


async def guardian_report_task(ctx: dict[str, Any]) -> dict[str, Any]:
    if not get_settings().guardian_enabled:
        return {"skipped": "disabled"}
    async with get_session_factory()() as session:
        report = await run_report(session)
    sent = await send_to_telegram(report)
    return {"report": report.id, "status": report.status, "telegram": sent}


async def guardian_telegram_task(ctx: dict[str, Any]) -> dict[str, Any]:
    """Answer the owner's questions on Telegram (etapa 3b)."""
    if not get_settings().guardian_enabled:
        return {"skipped": "disabled"}
    return {"answered": await handle_updates(ctx["redis"])}


async def guardian_action_task(ctx: dict[str, Any], action_id: int) -> dict[str, Any]:
    """Run one action the owner confirmed on Telegram (etapa 4)."""
    async with get_session_factory()() as session:
        action = (
            await session.exec(select(GuardianAction).where(GuardianAction.id == action_id))
        ).first()
        if action is None or action.status != ACTION_RUNNING:
            return {"skipped": "not confirmed"}
        text = await actions.execute(session, action, ctx["redis"])
    await send_text(text)
    return {"action": action_id, "status": action.status}


__all__ = ["guardian_action_task", "guardian_report_task", "guardian_telegram_task"]
