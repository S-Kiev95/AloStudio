"""scheduled messages: written in a conversation now, sent at their time (F5)

Revision ID: e8a0c2e4f6b9
Revises: f1b3d5e7a9c2
Create Date: 2026-12-06 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e8a0c2e4f6b9"
down_revision: str | None = "f1b3d5e7a9c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduled_messages",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("template_params", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("message_id", sa.BigInteger(), nullable=True),
        sa.Column("error", sa.String(32), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_scheduled_messages_account_id", "scheduled_messages", ["account_id"])
    op.create_index(
        "ix_scheduled_messages_conversation_id", "scheduled_messages", ["conversation_id"]
    )
    op.create_index(
        "ix_scheduled_messages_status_scheduled_at",
        "scheduled_messages",
        ["status", "scheduled_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_scheduled_messages_status_scheduled_at", table_name="scheduled_messages")
    op.drop_index("ix_scheduled_messages_conversation_id", table_name="scheduled_messages")
    op.drop_index("ix_scheduled_messages_account_id", table_name="scheduled_messages")
    op.drop_table("scheduled_messages")
