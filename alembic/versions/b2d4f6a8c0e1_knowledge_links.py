"""F12: links between knowledge pieces and products (the knowledge graph).

Revision ID: b2d4f6a8c0e1
Revises: a9c1e3f5b7d0
Create Date: 2026-12-18
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "b2d4f6a8c0e1"
down_revision = "a9c1e3f5b7d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_links",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "chunk_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_chunks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("term", sa.String(255), nullable=False),
        sa.UniqueConstraint("chunk_id", "product_id", name="uq_knowledge_links_chunk_product"),
    )
    op.create_index(
        "ix_knowledge_links_account_product", "knowledge_links", ["account_id", "product_id"]
    )
    op.create_table(
        "knowledge_link_states",
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("knowledge_link_states")
    op.drop_table("knowledge_links")
