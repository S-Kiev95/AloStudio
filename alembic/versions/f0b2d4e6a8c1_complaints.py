"""Complaints (reclamos) taken by the AI, and each account's settings for them.

Revision ID: f0b2d4e6a8c1
Revises: e8a0c2d4f6b9
Create Date: 2026-12-20
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "f0b2d4e6a8c1"
down_revision = "e8a0c2d4f6b9"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "complaint_settings",
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("id_label", sa.String(80), nullable=True),
        sa.Column("id_field", sa.String(80), nullable=True),
        sa.Column("ask_for", sa.Text(), nullable=True),
        sa.Column("rules", sa.Text(), nullable=True),
        *_stamps(),
    )
    op.create_table(
        "complaints",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column(
            "contact_id",
            sa.BigInteger(),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "inbox_id",
            sa.BigInteger(),
            sa.ForeignKey("inboxes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("via", sa.String(8), nullable=False),
        sa.Column("claimed_name", sa.String(160), nullable=False),
        sa.Column("claimed_id", sa.String(80), nullable=False),
        sa.Column("id_label", sa.String(80), nullable=False),
        sa.Column("identity", sa.String(16), nullable=False, server_default="unknown"),
        sa.Column("identity_detail", sa.JSON(), nullable=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("request", sa.Text(), nullable=True),
        sa.Column("assessment", sa.String(16), nullable=True),
        sa.Column("assessment_reason", sa.Text(), nullable=True),
        sa.Column("assessment_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("assessment_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("identity_verified", sa.Boolean(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="new"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_by_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        *_stamps(),
        sa.UniqueConstraint("account_id", "number", name="uq_complaints_account_number"),
    )
    op.create_index(
        "index_complaints_on_account_status_created",
        "complaints",
        ["account_id", "status", "created_at"],
    )
    op.create_index("index_complaints_on_contact", "complaints", ["contact_id"])
    op.create_index("index_complaints_on_conversation", "complaints", ["conversation_id"])
    op.create_index("index_complaints_on_assessment", "complaints", ["assessment_status"])


def downgrade() -> None:
    op.drop_index("index_complaints_on_assessment", table_name="complaints")
    op.drop_index("index_complaints_on_conversation", table_name="complaints")
    op.drop_index("index_complaints_on_contact", table_name="complaints")
    op.drop_index("index_complaints_on_account_status_created", table_name="complaints")
    op.drop_table("complaints")
    op.drop_table("complaint_settings")
