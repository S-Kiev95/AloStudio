"""The company's Gmail for the Agent (F24): each account's connection, and the
question Google asks before running a call, kept while the person decides.

Revision ID: ce7aa026807c
Revises: 9fe047b97ce9
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "ce7aa026807c"
down_revision = "9fe047b97ce9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gmail_mcp_links",
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("google_email", sa.String(), nullable=True),
        sa.Column("refresh_token", sa.String(), nullable=False),
        sa.Column("access", sa.String(8), nullable=False),
        sa.Column(
            "connected_by_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.add_column(
        "agent_messages",
        sa.Column("approval", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agent_messages", "approval")
    op.drop_table("gmail_mcp_links")
