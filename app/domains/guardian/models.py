"""The Guardian's reports (PLAN.vigilante.md, etapa 3a).

One row per run: what it read from the server (``facts``), the status worked
out from them without AI, and the short summary Gemini wrote.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Column, DateTime, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin

STATUS_OK = "ok"
STATUS_WATCH = "watch"
STATUS_PROBLEM = "problem"
STATUSES = (STATUS_OK, STATUS_WATCH, STATUS_PROBLEM)

TRIGGER_SCHEDULE = "schedule"
TRIGGER_MANUAL = "manual"


class GuardianReport(TimestampMixin, table=True):
    __tablename__ = "guardian_reports"
    __table_args__ = (Index("index_guardian_reports_on_created_at", "created_at"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    period_start: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    period_end: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    status: str = Field(sa_column=Column(String(16), nullable=False))
    # ``[{"level": ok|watch|problem, "text": "..."}]``: why the status.
    findings: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False, server_default="[]")
    )
    facts: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSONB, nullable=False, server_default="{}")
    )
    summary: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))
    # The model that wrote ``summary``; empty when it was written without AI.
    model: str = Field(default="", sa_column=Column(String(64), nullable=False, server_default=""))
    trigger: str = Field(
        default=TRIGGER_SCHEDULE,
        sa_column=Column(String(16), nullable=False, server_default=TRIGGER_SCHEDULE),
    )
    requested_by_id: int | None = Field(default=None, sa_column=Column(BigInteger, nullable=True))


__all__ = [
    "STATUSES",
    "STATUS_OK",
    "STATUS_PROBLEM",
    "STATUS_WATCH",
    "TRIGGER_MANUAL",
    "TRIGGER_SCHEDULE",
    "GuardianReport",
]
