"""channel_web_widgets.appearance: how the website chat looks (F22)

Revision ID: a9c1e3f5b7d0
Revises: f8b0d2e4a6c8
Create Date: 2026-12-16 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a9c1e3f5b7d0"
down_revision: str | None = "f8b0d2e4a6c8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "channel_web_widgets",
        sa.Column("appearance", postgresql.JSONB(), nullable=False, server_default="{}"),
    )
    # AloStudio's blue for the new ones; the existing keep theirs.
    op.alter_column("channel_web_widgets", "widget_color", server_default="#2f5bf0")


def downgrade() -> None:
    op.alter_column("channel_web_widgets", "widget_color", server_default="#1f93ff")
    op.drop_column("channel_web_widgets", "appearance")
