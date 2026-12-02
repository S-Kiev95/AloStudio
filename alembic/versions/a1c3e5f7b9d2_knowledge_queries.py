"""knowledge base: who searched what (F19, paso 5)

Revision ID: a1c3e5f7b9d2
Revises: e4a6c8e0b2d5
Create Date: 2026-12-02 18:00:00.000000

``knowledge_queries`` keeps each search that found something: the agent or
person, the customer it was for, the question and the documents it read.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "a1c3e5f7b9d2"
down_revision: str | None = "e4a6c8e0b2d5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "knowledge_queries",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("via", sa.String(16), nullable=False),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "contact_id", sa.BigInteger(), sa.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("document_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_knowledge_queries_account", "knowledge_queries", ["account_id", "created_at"])
    # «Who read this document»: a containment search on the list.
    op.create_index(
        "ix_knowledge_queries_documents",
        "knowledge_queries",
        ["document_ids"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_queries_documents", table_name="knowledge_queries")
    op.drop_index("ix_knowledge_queries_account", table_name="knowledge_queries")
    op.drop_table("knowledge_queries")
