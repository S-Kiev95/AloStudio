"""Complaints (reclamos), taken by the AI in the chat and in calls.

The customer must say who they are (their full name and the datum the
business asks for) before the AI registers a complaint; a person reviews
each one in CRM → Reclamos. Two helpers for that person, never a decision:
what the customer said against their contact card (``identity``) and, in
the background, whether it seems to fall within the business's rules
(``assessment``).

For any type of business: what is asked, what identifies a customer and what
is accepted come from Ajustes → Reclamos, never from an example of one trade.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field

from app.core.base_model import TimestampMixin

# Where it came in: the chat AI or the voice AI.
VIA_CHAT = "chat"
VIA_CALL = "call"
VIAS = (VIA_CHAT, VIA_CALL)

# What a person decided.
STATUS_NEW = "new"
STATUS_IN_REVIEW = "in_review"
STATUS_RESOLVED = "resolved"
STATUS_NOT_PERTINENT = "not_pertinent"
# The person could not be verified as who they said (or as a customer).
STATUS_REJECTED_IDENTITY = "rejected_identity"
STATUSES = (
    STATUS_NEW,
    STATUS_IN_REVIEW,
    STATUS_RESOLVED,
    STATUS_NOT_PERTINENT,
    STATUS_REJECTED_IDENTITY,
)
OPEN_STATUSES = (STATUS_NEW, STATUS_IN_REVIEW)

# What they said against their contact card.
MATCH = "match"
MISMATCH = "mismatch"
UNKNOWN = "unknown"
IDENTITIES = (MATCH, MISMATCH, UNKNOWN)

# Whether it seems to fall within the business's rules (the AI's view).
LIKELY = "likely"
UNLIKELY = "unlikely"
UNCLEAR = "unclear"
VERDICTS = (LIKELY, UNLIKELY, UNCLEAR)

# How that view is going.
ASSESSMENT_PENDING = "pending"
ASSESSMENT_DONE = "done"
ASSESSMENT_FAILED = "failed"
# No OpenAI key in the installation: nobody will write one.
ASSESSMENT_OFF = "off"

NAME_MAX = 160
ID_MAX = 80
ID_LABEL_MAX = 80
ID_FIELD_MAX = 80
SUBJECT_MAX = 200
DETAIL_MAX = 4000
REQUEST_MAX = 1000
NOTES_MAX = 4000
ASK_FOR_MAX = 1000
RULES_MAX = 4000
REASON_MAX = 1500
# Said when the business wrote nothing (Ajustes → Reclamos): anybody has one,
# whatever the business and the country.
DEFAULT_ID_LABEL = "documento de identidad o número de cliente"


class ComplaintSettings(TimestampMixin, table=True):
    """Whether the account's AIs take complaints, and how (Ajustes → Reclamos)."""

    __tablename__ = "complaint_settings"

    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
        )
    )
    enabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    # What identifies the customer besides their full name ("número de
    # socio", "matrícula del auto"…); None: DEFAULT_ID_LABEL.
    id_label: str | None = Field(
        default=None, sa_column=Column(String(ID_LABEL_MAX), nullable=True)
    )
    # Where the contact card keeps it, to compare: "email", "phone" or
    # "attr:<key>" (a contact attribute); None: not compared.
    id_field: str | None = Field(
        default=None, sa_column=Column(String(ID_FIELD_MAX), nullable=True)
    )
    # What else the AI asks (when it happened, where, with whom…).
    ask_for: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    # What the business accepts and its deadlines: what the assessment reads.
    rules: str | None = Field(default=None, sa_column=Column(Text, nullable=True))


class Complaint(TimestampMixin, table=True):
    """One complaint. ``number`` counts per account (R-0001)."""

    __tablename__ = "complaints"
    __table_args__ = (
        UniqueConstraint("account_id", "number", name="uq_complaints_account_number"),
        Index("index_complaints_on_account_status_created", "account_id", "status", "created_at"),
        Index("index_complaints_on_contact", "contact_id"),
        Index("index_complaints_on_conversation", "conversation_id"),
        Index("index_complaints_on_assessment", "assessment_status"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    )
    number: int = Field(sa_column=Column(Integer, nullable=False))
    # A complaint is about a person: it goes with their contact.
    contact_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=True),
    )
    conversation_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
        ),
    )
    # Who may see it: the inbox's members and the administrators.
    inbox_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("inboxes.id", ondelete="SET NULL"), nullable=True),
    )
    via: str = Field(sa_column=Column(String(8), nullable=False))
    # Who they said they are, as they said it.
    claimed_name: str = Field(sa_column=Column(String(NAME_MAX), nullable=False))
    claimed_id: str = Field(sa_column=Column(String(ID_MAX), nullable=False))
    # What that datum was called when they said it.
    id_label: str = Field(sa_column=Column(String(ID_LABEL_MAX), nullable=False))
    identity: str = Field(
        default=UNKNOWN, sa_column=Column(String(16), nullable=False, server_default=UNKNOWN)
    )
    # Each comparison: {"name": match|mismatch|unknown, "id": …, "unproved": bool}.
    identity_detail: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON(none_as_null=True), nullable=True)
    )
    subject: str = Field(sa_column=Column(String(SUBJECT_MAX), nullable=False))
    detail: str = Field(sa_column=Column(Text, nullable=False))
    # What they ask for, if they said.
    request: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    assessment: str | None = Field(default=None, sa_column=Column(String(16), nullable=True))
    assessment_reason: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    assessment_status: str = Field(
        default=ASSESSMENT_PENDING,
        sa_column=Column(String(16), nullable=False, server_default=ASSESSMENT_PENDING),
    )
    assessment_attempts: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    # A person's word on who they are; None: not reviewed yet.
    identity_verified: bool | None = Field(default=None, sa_column=Column(Boolean, nullable=True))
    status: str = Field(
        default=STATUS_NEW, sa_column=Column(String(24), nullable=False, server_default=STATUS_NEW)
    )
    notes: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    reviewed_by_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    reviewed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    # When it left the open statuses.
    closed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


def code(number: int) -> str:
    """What the customer and the team call it."""
    return f"R-{number:04d}"


__all__ = [
    "ASSESSMENT_DONE",
    "ASSESSMENT_FAILED",
    "ASSESSMENT_OFF",
    "ASSESSMENT_PENDING",
    "DEFAULT_ID_LABEL",
    "IDENTITIES",
    "LIKELY",
    "MATCH",
    "MISMATCH",
    "OPEN_STATUSES",
    "STATUSES",
    "STATUS_IN_REVIEW",
    "STATUS_NEW",
    "STATUS_NOT_PERTINENT",
    "STATUS_REJECTED_IDENTITY",
    "STATUS_RESOLVED",
    "UNCLEAR",
    "UNKNOWN",
    "UNLIKELY",
    "VERDICTS",
    "VIAS",
    "VIA_CALL",
    "VIA_CHAT",
    "Complaint",
    "ComplaintSettings",
    "code",
]
