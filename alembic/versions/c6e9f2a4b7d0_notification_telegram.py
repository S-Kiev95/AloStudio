"""notification_settings: each person's notices on their own Telegram (F15)

Revision ID: c6e9f2a4b7d0
Revises: b5d8f1c3e6a9
Create Date: 2026-12-30 17:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c6e9f2a4b7d0"
down_revision: str | None = "b5d8f1c3e6a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "notification_settings",
        sa.Column(
            "telegram_subscriptions",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
    )
    op.add_column(
        "notification_settings",
        sa.Column("telegram_chat_id", sa.String(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("notification_settings", "telegram_chat_id")
    op.drop_column("notification_settings", "telegram_subscriptions")
