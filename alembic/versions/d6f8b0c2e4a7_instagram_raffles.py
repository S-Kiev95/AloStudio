"""F20: Instagram raffles and the people drawn in each one.

Revision ID: d6f8b0c2e4a7
Revises: c4e6a8b0d2f3
Create Date: 2026-12-18
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "d6f8b0c2e4a7"
down_revision = "c4e6a8b0d2f3"
branch_labels = None
depends_on = None


def _common() -> list[sa.Column]:
    return [
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.create_table(
        "instagram_raffles",
        *_common(),
        sa.Column(
            "channel_instagram_id",
            sa.BigInteger(),
            sa.ForeignKey("channel_instagram.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("ig_media_id", sa.String(), nullable=False),
        sa.Column("owner_username", sa.String(), nullable=True),
        sa.Column("permalink", sa.Text(), nullable=True),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("prize", sa.Text(), nullable=False),
        sa.Column("terms", sa.Text(), nullable=False),
        sa.Column("keyword", sa.String(64), nullable=True),
        sa.Column("winners", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("draw_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("drawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seed", sa.String(64), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_instagram_raffles_account_id", "instagram_raffles", ["account_id"])
    op.create_table(
        "instagram_raffle_entries",
        *_common(),
        sa.Column(
            "raffle_id",
            sa.BigInteger(),
            sa.ForeignKey("instagram_raffles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("participant", sa.String(), nullable=False),
        sa.Column("ticket", sa.String(64), nullable=False),
        sa.Column("username", sa.String(), nullable=True),
        sa.Column("ig_comment_id", sa.String(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("commented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discard_reason", sa.Text(), nullable=True),
        sa.Column("public_replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("private_replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("raffle_id", "participant", name="uq_instagram_raffle_entries_participant"),
        sa.UniqueConstraint("raffle_id", "position", name="uq_instagram_raffle_entries_position"),
    )
    op.create_index(
        "ix_instagram_raffle_entries_account_id", "instagram_raffle_entries", ["account_id"]
    )


def downgrade() -> None:
    op.drop_table("instagram_raffle_entries")
    op.drop_table("instagram_raffles")
