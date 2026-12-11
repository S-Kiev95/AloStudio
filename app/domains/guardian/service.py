"""The Guardian's daily report (PLAN.vigilante.md, etapa 3a).

Reads the server (``collect``), works out the status (``assess``), asks
Gemini for a short summary in Spanish and keeps it all in
``guardian_reports``. Only numbers and masked error lines go to Gemini;
without a key, or when it fails, the summary is the findings themselves.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import delete
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.guardian.assess import assess
from app.domains.guardian.collect import collect
from app.domains.guardian.models import (
    STATUS_OK,
    STATUS_PROBLEM,
    STATUS_WATCH,
    TRIGGER_SCHEDULE,
    GuardianReport,
)

log = logging.getLogger(__name__)

WINDOW_HOURS = 24
KEEP_DAYS = 90
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_TIMEOUT = httpx.Timeout(60.0, connect=10.0)

SYSTEM_PROMPT = (
    "Sos el Guardián de un servidor que corre AloStudio, una app de atención al "
    "cliente. Te paso lo que se midió en las últimas horas (JSON) y el estado ya "
    "calculado. Escribí para el dueño, que no es técnico, un resumen en español "
    "rioplatense de 3 a 6 líneas: primero si está todo bien o qué pasó, después "
    "qué conviene mirar y por qué, en orden de importancia. No inventes datos que "
    "no estén en el JSON, no propongas comandos y no repitas números sin decir qué "
    "significan. Si todo está bien, decilo en una o dos líneas."
)

_LEVEL_WORD = {STATUS_OK: "Bien", "watch": "Para mirar", STATUS_PROBLEM: "Problema"}


def plain_summary(status: str, findings: list[dict[str, str]]) -> str:
    """The summary without AI: the status and each finding on its own line."""
    if not findings:
        return "Todo bien: la app, la base y Redis respondieron y no hubo errores."
    lines = [f"{_LEVEL_WORD.get(status, status)}."]
    lines += [f"- {f['text']}" for f in findings]
    return "\n".join(lines)


async def ask_gemini(system: str, text: str) -> tuple[str, str] | None:
    """``(answer, model)`` from Gemini, or None when there is no key or it fails."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
    }
    try:
        async with httpx.AsyncClient(timeout=GEMINI_TIMEOUT) as client:
            resp = await client.post(
                GEMINI_URL.format(model=settings.guardian_model),
                headers={"x-goog-api-key": settings.gemini_api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        answer = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
        log.warning("guardian.gemini_failed error=%s", type(exc).__name__)
        return None
    if not answer:
        return None
    return answer, str(data.get("modelVersion") or settings.guardian_model)[:64]


async def ai_summary(
    status: str, findings: list[dict[str, str]], facts: dict[str, Any]
) -> tuple[str, str] | None:
    """``(summary, model)`` from Gemini, or None to fall back."""
    return await ask_gemini(
        SYSTEM_PROMPT,
        json.dumps(
            {"estado": status, "hallazgos": findings, "datos": facts},
            ensure_ascii=False,
            default=str,
        ),
    )


async def run_report(
    session: AsyncSession,
    *,
    trigger: str = TRIGGER_SCHEDULE,
    requested_by_id: int | None = None,
    now: datetime | None = None,
) -> GuardianReport:
    """Read the server, write the report and keep it."""
    end = now or datetime.now(UTC)
    facts = await collect(end, WINDOW_HOURS)
    status, findings = assess(facts)
    written = await ai_summary(status, findings, facts)
    summary, model = written if written else (plain_summary(status, findings), "")
    report = GuardianReport(
        period_start=end - timedelta(hours=WINDOW_HOURS),
        period_end=end,
        status=status,
        findings=findings,
        facts=facts,
        summary=summary,
        model=model,
        trigger=trigger,
        requested_by_id=requested_by_id,
    )
    session.add(report)
    await session.exec(
        delete(GuardianReport).where(
            col(GuardianReport.created_at) < end - timedelta(days=KEEP_DAYS)
        )
    )
    await session.commit()
    await session.refresh(report)
    log.info("guardian.report id=%s status=%s ai=%s", report.id, status, bool(model))
    return report


_STATUS_TITLE = {STATUS_OK: "Todo bien", STATUS_WATCH: "Para mirar", STATUS_PROBLEM: "Problema"}


async def send_to_telegram(report: GuardianReport) -> bool:
    """The report to the owner's Telegram chat, when one is configured."""
    settings = get_settings()
    token = settings.guardian_telegram_bot_token
    chat_id = settings.guardian_telegram_chat_id
    if not token or not chat_id:
        return False
    title = _STATUS_TITLE.get(report.status, report.status)
    text = f"Vigilante de AloStudio: {title}\n\n{report.summary}"[:4000]
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text},
            )
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        # The class only: the URL carries the token.
        log.warning("guardian.telegram_failed error=%s", type(exc).__name__)
        return False
    return True


async def list_reports(session: AsyncSession, *, limit: int = 30) -> list[GuardianReport]:
    rows = await session.exec(
        select(GuardianReport).order_by(col(GuardianReport.id).desc()).limit(limit)
    )
    return list(rows.all())


def present(report: GuardianReport, *, with_facts: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": report.id,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "period_start": report.period_start.isoformat(),
        "period_end": report.period_end.isoformat(),
        "status": report.status,
        "findings": report.findings,
        "summary": report.summary,
        "model": report.model,
        "trigger": report.trigger,
    }
    if with_facts:
        out["facts"] = report.facts
    return out


__all__ = [
    "ai_summary",
    "ask_gemini",
    "list_reports",
    "plain_summary",
    "present",
    "run_report",
    "send_to_telegram",
]
