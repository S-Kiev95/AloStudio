"""Links between knowledge pieces and products (F12).

``knowledge_links`` is derived data: it's rebuilt for a whole account when
its products or its ready documents change (``knowledge_link_states``
keeps a signature of both), and rows go with their piece, document or
product (``ON DELETE CASCADE``).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlmodel import Field, SQLModel


class KnowledgeLink(SQLModel, table=True):
    __tablename__ = "knowledge_links"
    __table_args__ = (
        UniqueConstraint("chunk_id", "product_id", name="uq_knowledge_links_chunk_product"),
        Index("ix_knowledge_links_account_product", "account_id", "product_id"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(sa_column=Column(BigInteger, nullable=False))
    chunk_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("knowledge_chunks.id", ondelete="CASCADE"), nullable=False
        )
    )
    document_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False
        )
    )
    product_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    )
    # The words that matched: the product's name or its SKU.
    term: str = Field(sa_column=Column(String(255), nullable=False))


class KnowledgeLinkState(SQLModel, table=True):
    __tablename__ = "knowledge_link_states"

    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
        )
    )
    signature: str = Field(sa_column=Column(String(64), nullable=False))
    linked_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))


__all__ = ["KnowledgeLink", "KnowledgeLinkState"]
