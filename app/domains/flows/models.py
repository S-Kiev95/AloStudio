"""Flows (F25): what a business drew, and each person who went through it.

A :class:`Flow` has a draft, which changes as it is edited, and the number of
the version that answers customers. Publishing keeps the draft as a
:class:`FlowVersion` that never changes again, so whoever is half way through
finishes the one they started.

A :class:`FlowRun` is one person in one flow; at most one of a conversation is
under way. ``pending`` is what it has left to do, one thing after the other:
each button they tapped, and what comes after each wait. ``status`` says what
it waits for, and ``resume_at`` from when a worker can take it:

  * ``running``: it has something to do. ``resume_at`` is the moment it was
    queued and, while a worker has it, when that worker counts as dead;
  * ``waiting``: for the customer to answer (or, after a comment, for
    Instagram to take the message). With a wait under way too, until its time;
  * ``sleeping``: only for the time of a wait;
  * ``ended``, with the ``reason``.

A :class:`FlowStep` is one block that ran. A tap is another, that names the
step whose message had the button.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin

# Flow.status
DRAFT = "draft"
ACTIVE = "active"
PAUSED = "paused"

# FlowRun.status
RUNNING = "running"
WAITING = "waiting"
SLEEPING = "sleeping"
ENDED = "ended"

# Why a run ended.
FINISHED = "finished"
PERSON = "person"  # Somebody of the team wrote.
OTHER = "other"  # The customer wrote something else.
REPLACED = "replaced"  # Another flow started.
OPT_OUT = "opt_out"
WINDOW = "window"  # 24 h without the customer writing.
STEPS = "steps"
FAILED = "failed"
STOPPED = "stopped"  # The flow was paused.


def _id() -> Any:
    return Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))


def _ref(target: str, *, ondelete: str = "CASCADE", nullable: bool = False) -> Any:
    column = Column(BigInteger, ForeignKey(target, ondelete=ondelete), nullable=nullable)
    return Field(default=None, sa_column=column) if nullable else Field(sa_column=column)


class Flow(TimestampMixin, table=True):
    __tablename__ = "flows"
    __table_args__ = (
        Index("ix_flows_account_id", "account_id"),
        Index("ix_flows_inbox_id", "inbox_id"),
    )

    id: int | None = _id()
    account_id: int = _ref("accounts.id")
    # Without one (its inbox was deleted) it can't be published.
    inbox_id: int | None = _ref("inboxes.id", ondelete="SET NULL", nullable=True)
    name: str = Field(sa_column=Column(String(120), nullable=False))
    status: str = Field(
        default=DRAFT, sa_column=Column(String(10), nullable=False, server_default=DRAFT)
    )
    draft: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    # The number of the version customers get.
    version: int | None = Field(default=None, sa_column=Column(Integer, nullable=True))
    # A flow for «the next post»: the one it turned out to be.
    next_media_id: str | None = Field(default=None, sa_column=Column(String(64), nullable=True))
    user_id: int | None = _ref("users.id", ondelete="SET NULL", nullable=True)


class FlowVersion(TimestampMixin, table=True):
    __tablename__ = "flow_versions"
    __table_args__ = (
        UniqueConstraint("flow_id", "number", name="uq_flow_versions_flow_number"),
        Index("ix_flow_versions_account_id", "account_id"),
    )

    id: int | None = _id()
    account_id: int = _ref("accounts.id")
    flow_id: int = _ref("flows.id")
    number: int = Field(sa_column=Column(Integer, nullable=False))
    graph: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    user_id: int | None = _ref("users.id", ondelete="SET NULL", nullable=True)


class FlowRun(TimestampMixin, table=True):
    __tablename__ = "flow_runs"
    __table_args__ = (
        Index("ix_flow_runs_account_id", "account_id"),
        Index("ix_flow_runs_flow_contact", "flow_id", "contact_id"),
        Index("ix_flow_runs_contact_id", "contact_id"),
        Index("ix_flow_runs_comment_id", "comment_id"),
        Index("ix_flow_runs_conversation_id", "conversation_id"),
        Index(
            "uq_flow_runs_one_per_conversation",
            "conversation_id",
            unique=True,
            postgresql_where=text("status <> 'ended'"),
        ),
        Index(
            "ix_flow_runs_resume_at",
            "resume_at",
            postgresql_where=text("resume_at IS NOT NULL"),
        ),
    )

    id: int | None = _id()
    account_id: int = _ref("accounts.id")
    flow_id: int = _ref("flows.id")
    version_id: int = _ref("flow_versions.id")
    # Both unknown for a comment until Instagram says who wrote it.
    contact_id: int | None = _ref("contacts.id", nullable=True)
    conversation_id: int | None = _ref("conversations.id", nullable=True)
    comment_id: int | None = _ref("instagram_comments.id", ondelete="SET NULL", nullable=True)
    status: str = Field(sa_column=Column(String(10), nullable=False))
    reason: str | None = Field(default=None, sa_column=Column(String(10), nullable=True))
    # What they can answer in their own words: the last message, if it asks.
    node_id: str | None = Field(default=None, sa_column=Column(String(32), nullable=True))
    # The exits to follow, in order: ``node`` and ``port``, ``at`` (from
    # when), ``unless_they_write`` and ``unanswered`` (the customer's message
    # it comes from, until it says something).
    pending: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False, server_default="[]")
    )
    resume_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    # Blocks run since the customer last answered.
    steps: int = Field(default=0, sa_column=Column(Integer, nullable=False, server_default="0"))


class FlowStep(TimestampMixin, table=True):
    __tablename__ = "flow_steps"
    __table_args__ = (
        Index("ix_flow_steps_account_id", "account_id"),
        Index("ix_flow_steps_run_id", "run_id"),
        Index("ix_flow_steps_message_id", "message_id"),
        Index("ix_flow_steps_parent_id", "parent_id"),
    )

    id: int | None = _id()
    account_id: int = _ref("accounts.id")
    run_id: int = _ref("flow_runs.id")
    node_id: str = Field(sa_column=Column(String(32), nullable=False))
    # The exit it took; for a tap, the button.
    port: str | None = Field(default=None, sa_column=Column(String(32), nullable=True))
    # What it sent; for a tap, what the customer's tap arrived as.
    message_id: int | None = _ref("messages.id", ondelete="SET NULL", nullable=True)
    parent_id: int | None = _ref("flow_steps.id", nullable=True)


__all__ = [
    "ACTIVE",
    "DRAFT",
    "ENDED",
    "FAILED",
    "FINISHED",
    "OPT_OUT",
    "OTHER",
    "PAUSED",
    "PERSON",
    "REPLACED",
    "RUNNING",
    "SLEEPING",
    "STEPS",
    "STOPPED",
    "WAITING",
    "WINDOW",
    "Flow",
    "FlowRun",
    "FlowStep",
    "FlowVersion",
]
