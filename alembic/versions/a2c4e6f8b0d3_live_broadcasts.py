"""Live streams scheduled from AloStudio (YouTube).

Revision ID: a2c4e6f8b0d3
Revises: f0b2d4e6a8c1
Create Date: 2026-12-21
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "a2c4e6f8b0d3"
down_revision = "f0b2d4e6a8c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "live_broadcasts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "channel_id",
            sa.BigInteger(),
            sa.ForeignKey("publishing_channels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("privacy_status", sa.String(), nullable=False),
        sa.Column("made_for_kids", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("auto_stop", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("state", sa.String(), nullable=False, server_default="scheduled"),
        sa.Column("receiving", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.Column("stream_id", sa.String(), nullable=True),
        sa.Column("chat_id", sa.String(), nullable=True),
        sa.Column("ingest", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("chat", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_live_broadcasts_channel_id", "live_broadcasts", ["channel_id"])
    op.create_index(
        "ix_live_broadcasts_account_scheduled", "live_broadcasts", ["account_id", "scheduled_for"]
    )


def downgrade() -> None:
    op.drop_table("live_broadcasts")
