"""notifications: people who already chose their notices get the new one

The notice that a webhook fails (``webhook_failed``) starts on for everybody,
like every type does for who never opened that screen. Whoever turned every
notice of a channel off stays that way.

Revision ID: d7f0a3b5c8e1
Revises: c6e9f2a4b7d0
Create Date: 2026-12-31 14:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "d7f0a3b5c8e1"
down_revision: str | None = "c6e9f2a4b7d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("email_subscriptions", "push_subscriptions", "telegram_subscriptions")


def upgrade() -> None:
    for column in _COLUMNS:
        op.execute(
            f"UPDATE notification_settings SET {column} = "
            f"({column}::jsonb || '[\"webhook_failed\"]'::jsonb)::json "
            f"WHERE json_array_length({column}) > 0 "
            f"AND NOT ({column}::jsonb ? 'webhook_failed')"
        )


def downgrade() -> None:
    for column in _COLUMNS:
        op.execute(
            f"UPDATE notification_settings SET {column} = "
            f"({column}::jsonb - 'webhook_failed')::json"
        )
