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


# Etapa 4: what the owner can ask the Guardian to do, each one confirmed.
ACTION_RESTORE_TEST = "restore_test"
ACTION_RESTART = "restart"
ACTION_CLEAR_QUEUE = "clear_queue"
ACTION_KINDS = (ACTION_RESTORE_TEST, ACTION_RESTART, ACTION_CLEAR_QUEUE)

ACTION_PENDING = "pending"  # waiting for the owner's confirmation
ACTION_RUNNING = "running"
ACTION_DONE = "done"
ACTION_FAILED = "failed"
ACTION_CANCELLED = "cancelled"
ACTION_EXPIRED = "expired"


class GuardianAction(TimestampMixin, table=True):
    """One action the owner asked for: who, when it was confirmed, how it went."""

    __tablename__ = "guardian_actions"
    __table_args__ = (Index("index_guardian_actions_on_created_at", "created_at"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    kind: str = Field(sa_column=Column(String(32), nullable=False))
    # The service for a restart (backend, worker, panel); empty otherwise.
    target: str = Field(default="", sa_column=Column(String(32), nullable=False, server_default=""))
    status: str = Field(
        default=ACTION_PENDING,
        sa_column=Column(String(16), nullable=False, server_default=ACTION_PENDING),
    )
    # The Telegram chat that asked and confirmed.
    chat_id: str = Field(
        default="", sa_column=Column(String(64), nullable=False, server_default="")
    )
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    finished_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    result: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))


__all__ = [
    "ACTION_CANCELLED",
    "ACTION_CLEAR_QUEUE",
    "ACTION_DONE",
    "ACTION_EXPIRED",
    "ACTION_FAILED",
    "ACTION_KINDS",
    "ACTION_PENDING",
    "ACTION_RESTART",
    "ACTION_RESTORE_TEST",
    "ACTION_RUNNING",
    "STATUSES",
    "STATUS_OK",
    "STATUS_PROBLEM",
    "STATUS_WATCH",
    "TRIGGER_MANUAL",
    "TRIGGER_SCHEDULE",
    "GuardianAction",
    "GuardianReport",
]
