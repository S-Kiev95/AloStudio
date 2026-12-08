"""A message someone on the team scheduled in a conversation (F5).

It waits here until its time, when the worker sends it as the person who
last wrote it. On WhatsApp, free text only goes out within 24 h of the
contact's last message: one whose window closed in the meantime fails, and
its author hears it, instead of being rejected by Meta. A template goes out
any time.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin

# Waiting for its time; taken by a worker run that is sending it; went out
# (``message_id``); or did not (``error``). Cancelling one deletes it.
STATUS_PENDING = "pending"
STATUS_SENDING = "sending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"

# Why one failed: the WhatsApp window closed before its time, or the
# channel refused it, sending it raised (the log says why) or the run
# sending it stopped half way.
ERROR_WINDOW_CLOSED = "window_closed"
ERROR_SEND_FAILED = "send_failed"


class ScheduledMessage(TimestampMixin, table=True):
    __tablename__ = "scheduled_messages"
    __table_args__ = (
        Index("ix_scheduled_messages_account_id", "account_id"),
        Index("ix_scheduled_messages_conversation_id", "conversation_id"),
        Index("ix_scheduled_messages_status_scheduled_at", "status", "scheduled_at"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    conversation_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
        ),
    )
    # Who wrote or last changed it: it goes out as theirs.
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    content: str = Field(sa_column=Column(Text, nullable=False))
    # A WhatsApp template, shaped like the composer sends it
    # (``{"name", "language", "processed_params"}``); ``content`` is its text.
    template_params: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSONB, nullable=True)
    )
    scheduled_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    status: str = Field(
        default=STATUS_PENDING,
        sa_column=Column(String(16), nullable=False, server_default=STATUS_PENDING),
    )
    # The message it became.
    message_id: int | None = Field(default=None, sa_column=Column(BigInteger, nullable=True))
    error: str | None = Field(default=None, sa_column=Column(String(32), nullable=True))


__all__ = [
    "ERROR_SEND_FAILED",
    "ERROR_WINDOW_CLOSED",
    "STATUS_FAILED",
    "STATUS_PENDING",
    "STATUS_SENDING",
    "STATUS_SENT",
    "ScheduledMessage",
]
