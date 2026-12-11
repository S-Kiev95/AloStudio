"""channel post history: every post of a channel with its figures (F18)

Revision ID: e7a9c1b3d5f8
Revises: d6f8a0c2e4b7
Create Date: 2026-12-06 12:00:00.000000

``publishing_channel_posts`` keeps the posts the network lists for each
channel (published from AloStudio or not) with their lifetime figures, so
the composer can say how a new post usually does.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e7a9c1b3d5f8"
down_revision: str | None = "d6f8a0c2e4b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "publishing_channel_posts",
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
        sa.Column("external_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "metrics", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("metrics_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "channel_id", "external_id", name="uniq_publishing_channel_posts_external"
        ),
    )
    op.create_index(
        "index_publishing_channel_posts_on_channel_kind",
        "publishing_channel_posts",
        ["channel_id", "kind"],
    )


def downgrade() -> None:
    op.drop_index(
        "index_publishing_channel_posts_on_channel_kind", table_name="publishing_channel_posts"
    )
    op.drop_table("publishing_channel_posts")
