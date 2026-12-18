"""F19: several knowledge bases per account, each with its audience.

Revision ID: c4e6a8b0d2f3
Revises: b2d4f6a8c0e1
Create Date: 2026-12-18

Each account that has documents gets a base «General» and its documents
go in it with the permissions they have: the base starts with the upload
form's defaults (no customers, the whole team) and changes nothing until
someone edits it.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c4e6a8b0d2f3"
down_revision = "b2d4f6a8c0e1"
branch_labels = None
depends_on = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.create_table(
        "knowledge_bases",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("customers", sa.String(16), nullable=False, server_default="none"),
        sa.Column("team", sa.String(16), nullable=False, server_default="all"),
        *_timestamps(),
    )
    op.create_index("ix_knowledge_bases_account", "knowledge_bases", ["account_id", "id"])
    op.create_table(
        "knowledge_base_grants",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "base_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("team_id", sa.BigInteger(), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_knowledge_base_grants_base", "knowledge_base_grants", ["base_id"])

    op.add_column(
        "knowledge_documents",
        sa.Column(
            "base_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.execute(
        "INSERT INTO knowledge_bases (account_id, name) "
        "SELECT DISTINCT account_id, 'General' FROM knowledge_documents"
    )
    op.execute(
        "UPDATE knowledge_documents d SET base_id = b.id "
        "FROM knowledge_bases b WHERE b.account_id = d.account_id"
    )
    op.alter_column("knowledge_documents", "base_id", nullable=False)
    op.create_index("ix_knowledge_documents_base", "knowledge_documents", ["base_id"])


def downgrade() -> None:
    op.drop_index("ix_knowledge_documents_base", table_name="knowledge_documents")
    op.drop_column("knowledge_documents", "base_id")
    op.drop_table("knowledge_base_grants")
    op.drop_table("knowledge_bases")
