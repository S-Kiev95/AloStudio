"""The account's documents, who may read them, and their searchable pieces
(F19, ``PLAN.fases-futuras.md``).

The documents go in bases (:class:`KnowledgeBase`): «Menú y atención al
cliente», «Manual del personal». A base has the audience its documents
take, and each AI bot searches the bases chosen in its settings.

Who sees a document is two choices made when it is uploaded:

* **customers** — what the agents that talk to customers may use:
  ``none`` (internal), ``all`` (any customer: prices, rules, FAQ) or
  ``contact`` (only when talking with ``contact_id``: their contract);
* **team** — what the people of the account (and the agents that work
  for them) may use: ``all``, ``some`` (the users and teams in
  :class:`KnowledgeGrant`) or ``admins``. Administrators see everything.

The permission is applied in the query, before ranking, with the customer
or the user taken from the context — never from what a model says.
"""

from __future__ import annotations

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin
from app.core.embeddings import GEMMA_DIM

STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_READY = "ready"
STATUS_FAILED = "failed"
STATUSES = (STATUS_PENDING, STATUS_PROCESSING, STATUS_READY, STATUS_FAILED)

CUSTOMERS_NONE = "none"
CUSTOMERS_ALL = "all"
CUSTOMERS_CONTACT = "contact"
CUSTOMER_SCOPES = (CUSTOMERS_NONE, CUSTOMERS_ALL, CUSTOMERS_CONTACT)

TEAM_ALL = "all"
TEAM_SOME = "some"
TEAM_ADMINS = "admins"
TEAM_SCOPES = (TEAM_ALL, TEAM_SOME, TEAM_ADMINS)

# Who reads the file: the main worker (text) or the media worker (OCR and
# speech to text, low priority; ``app.workers.transcription``).
READER_TEXT = "text"
READER_MEDIA = "media"

# Who searched (:class:`KnowledgeQuery`): the AI that chats with customers,
# the voice one, an MCP client (the panel's Agent, an app, a token) or a
# person trying it in Ajustes.
VIA_CHAT = "chat"
VIA_VOICE = "voice"
VIA_MCP = "mcp"
VIA_PANEL = "panel"
VIAS = (VIA_CHAT, VIA_VOICE, VIA_MCP, VIA_PANEL)


class KnowledgeBase(TimestampMixin, table=True):
    """A group of documents for one audience. Its ``customers`` (``none`` or
    ``all``: one customer's document is a document's choice) and ``team``
    (with :class:`KnowledgeBaseGrant` for ``some``) are what the documents
    uploaded into it take, and changing them changes its documents'."""

    __tablename__ = "knowledge_bases"
    __table_args__ = (Index("ix_knowledge_bases_account", "account_id", "id"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
        )
    )
    name: str = Field(sa_column=Column(String(120), nullable=False))
    customers: str = Field(
        default=CUSTOMERS_NONE,
        sa_column=Column(String(16), nullable=False, server_default=CUSTOMERS_NONE),
    )
    team: str = Field(
        default=TEAM_ALL, sa_column=Column(String(16), nullable=False, server_default=TEAM_ALL)
    )


class KnowledgeBaseGrant(TimestampMixin, table=True):
    """A base's ``team == "some"``: a user or a team its documents are for."""

    __tablename__ = "knowledge_base_grants"
    __table_args__ = (Index("ix_knowledge_base_grants_base", "base_id"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    base_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
        )
    )
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    )
    team_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
    )


class KnowledgeDocument(TimestampMixin, table=True):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        Index("ix_knowledge_documents_account", "account_id", "id"),
        Index("ix_knowledge_documents_base", "base_id"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
        )
    )
    # The base it is in; deleting the base deletes its documents.
    base_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
        )
    )
    title: str = Field(sa_column=Column(String(255), nullable=False))
    filename: str = Field(sa_column=Column(String(255), nullable=False))
    content_type: str | None = Field(default=None, sa_column=Column(String(255), nullable=True))
    size_bytes: int = Field(default=0, sa_column=Column(BigInteger, nullable=False))
    file_url: str = Field(sa_column=Column(Text, nullable=False))
    status: str = Field(
        default=STATUS_PENDING, sa_column=Column(String(16), nullable=False, server_default=STATUS_PENDING)
    )
    # Why it could not be read, in words for the panel; on a ready one,
    # what was left out (scanned pages without OCR on the server).
    error: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    reader: str = Field(
        default=READER_TEXT,
        sa_column=Column(String(16), nullable=False, server_default=READER_TEXT),
    )
    # How long an audio or video is, once heard.
    duration_seconds: int | None = Field(default=None, sa_column=Column(Integer, nullable=True))
    customers: str = Field(
        default=CUSTOMERS_NONE,
        sa_column=Column(String(16), nullable=False, server_default=CUSTOMERS_NONE),
    )
    # For ``customers == "contact"``; the document goes with the contact.
    contact_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=True),
    )
    team: str = Field(
        default=TEAM_ALL, sa_column=Column(String(16), nullable=False, server_default=TEAM_ALL)
    )
    uploaded_by_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    chunks_count: int = Field(default=0, sa_column=Column(Integer, nullable=False, server_default="0"))
    processed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class KnowledgeGrant(TimestampMixin, table=True):
    """``team == "some"``: a user or a team that may read the document."""

    __tablename__ = "knowledge_grants"
    __table_args__ = (Index("ix_knowledge_grants_document", "document_id"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    document_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
        )
    )
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    )
    team_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
    )


class KnowledgeChunk(TimestampMixin, table=True):
    """A piece of a document: its text, where it comes from and its vector."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_knowledge_chunks_document", "document_id", "position"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    document_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
        )
    )
    account_id: int = Field(sa_column=Column(BigInteger, nullable=False, index=True))
    position: int = Field(sa_column=Column(Integer, nullable=False))
    content: str = Field(sa_column=Column(Text, nullable=False))
    # «página 3», «hoja Precios, filas 2 a 40».
    source: str | None = Field(default=None, sa_column=Column(String(255), nullable=True))
    embedding: list[float] | None = Field(
        default=None, sa_column=Column(Vector(GEMMA_DIM), nullable=True)
    )


class KnowledgeQuery(TimestampMixin, table=True):
    """A search that found something: who asked, for which customer, what,
    and which documents it read from. Searches that find nothing are not
    kept. Goes with the account and with the contact."""

    __tablename__ = "knowledge_queries"
    __table_args__ = (
        Index("ix_knowledge_queries_account", "account_id", "created_at"),
        Index("ix_knowledge_queries_documents", "document_ids", postgresql_using="gin"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
        )
    )
    via: str = Field(sa_column=Column(String(16), nullable=False))
    # The person who asked (MCP as a person, a test in the panel).
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    # The customer the answer was for.
    contact_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=True),
    )
    query: str = Field(sa_column=Column(Text, nullable=False))
    document_ids: list[int] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False, server_default="[]")
    )


__all__ = [
    "CUSTOMERS_ALL",
    "CUSTOMERS_CONTACT",
    "CUSTOMERS_NONE",
    "CUSTOMER_SCOPES",
    "READER_MEDIA",
    "READER_TEXT",
    "STATUSES",
    "STATUS_FAILED",
    "STATUS_PENDING",
    "STATUS_PROCESSING",
    "STATUS_READY",
    "TEAM_ADMINS",
    "TEAM_ALL",
    "TEAM_SCOPES",
    "TEAM_SOME",
    "VIAS",
    "VIA_CHAT",
    "VIA_MCP",
    "VIA_PANEL",
    "VIA_VOICE",
    "KnowledgeBase",
    "KnowledgeBaseGrant",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "KnowledgeGrant",
    "KnowledgeQuery",
]
