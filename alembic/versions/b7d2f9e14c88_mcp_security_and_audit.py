"""mcp: hash mcp_tokens with sha256 and add mcp_audit_logs table

Revision ID: b7d2f9e14c88
Revises: a4c8e1f29b03
Create Date: 2026-11-28 14:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7d2f9e14c88"
down_revision: str | None = "a4c8e1f29b03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE mcp_tokens "
        "SET token = 'sha256:' || encode(sha256(convert_to(token, 'UTF8')), 'hex') "
        "WHERE token NOT LIKE 'sha256:%'"
    )
    op.create_table(
        "mcp_audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("auth_kind", sa.String(), nullable=False),
        sa.Column("app_name", sa.String(), nullable=False),
        sa.Column("tool_name", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_mcp_audit_logs_account_created_at",
        "mcp_audit_logs",
        ["account_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_mcp_audit_logs_account_created_at", table_name="mcp_audit_logs")
    op.drop_table("mcp_audit_logs")
