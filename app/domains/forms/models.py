"""WhatsApp forms (F20, third stage): WhatsApp Flows.

A form is a set of questions (text, number, e-mail, phone, date, one or
several options) on one or more pages. It goes out in a WhatsApp chat as a
message with a button that opens it, or as a template whose button opens it.
Meta keeps the form as a Flow of each WhatsApp Business Account it is sent
from (``meta_flows``). When the contact finishes it, the answers come back
in the chat; ``key`` travels inside them, so they name the form by
themselves. Every submission is kept: a contact may fill it more than once.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin


class WhatsappForm(TimestampMixin, table=True):
    __tablename__ = "whatsapp_forms"
    __table_args__ = (
        Index("ix_whatsapp_forms_account_id", "account_id"),
        Index("ix_whatsapp_forms_key", "key", unique=True),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    # Random; it rides in every submission and names the form.
    key: str = Field(sa_column=Column(String(32), nullable=False))
    # Shown on top of each page of the form.
    title: str = Field(sa_column=Column(String(64), nullable=False))
    # Shown before the first question.
    intro: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    # The chat message and its button that opens the form.
    message: str = Field(sa_column=Column(Text, nullable=False))
    cta: str = Field(sa_column=Column(String(32), nullable=False))
    # [{key, type, label, help, required, options, contact_attribute, new_page}]
    questions: list[Any] = Field(sa_column=Column(JSONB, nullable=False))
    # {waba_id: {"id": flow id, "status": "DRAFT" | "PUBLISHED"}}
    meta_flows: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSONB, nullable=False, server_default="{}")
    )
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


class WhatsappFormResponse(TimestampMixin, table=True):
    __tablename__ = "whatsapp_form_responses"
    __table_args__ = (
        Index("ix_whatsapp_form_responses_form_id", "form_id"),
        Index("ix_whatsapp_form_responses_account_id", "account_id"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    form_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("whatsapp_forms.id", ondelete="CASCADE"), nullable=False
        ),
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
    # {question key: text, or a list of texts for several options}
    answers: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    submitted_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))


__all__ = ["WhatsappForm", "WhatsappFormResponse"]
