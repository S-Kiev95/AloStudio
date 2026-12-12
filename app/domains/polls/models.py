"""WhatsApp polls (F20, first stage).

A poll is a question with 2 to 10 options. It goes out in a WhatsApp chat
as an interactive message: buttons when it has up to 3 options, a list
when it has more. Each button or row carries ``poll:{poll_id}:{index}``,
so the contact's tap names the poll and the option by itself. A contact
has one answer per poll: answering again replaces it.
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
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin


class Poll(TimestampMixin, table=True):
    __tablename__ = "polls"
    __table_args__ = (Index("ix_polls_account_id", "account_id"),)

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    question: str = Field(sa_column=Column(Text, nullable=False))
    # The option titles, in order; an answer keeps the index and the title.
    options: list[Any] = Field(sa_column=Column(JSONB, nullable=False))
    # When set, each answer is also saved in this attribute of the contact.
    contact_attribute: str | None = Field(
        default=None, sa_column=Column(String(64), nullable=True)
    )
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


class PollAnswer(TimestampMixin, table=True):
    __tablename__ = "poll_answers"
    __table_args__ = (
        UniqueConstraint("poll_id", "contact_id", name="uq_poll_answers_poll_contact"),
        Index("ix_poll_answers_account_id", "account_id"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    poll_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("polls.id", ondelete="CASCADE"), nullable=False),
    )
    contact_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False),
    )
    conversation_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
        ),
    )
    option_index: int = Field(sa_column=Column(Integer, nullable=False))
    option: str = Field(sa_column=Column(String(64), nullable=False))
    answered_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))


__all__ = ["Poll", "PollAnswer"]
