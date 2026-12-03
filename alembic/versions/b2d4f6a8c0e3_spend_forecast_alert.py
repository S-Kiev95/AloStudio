"""spend caps: when the forecast alert went out (F18)

Revision ID: b2d4f6a8c0e3
Revises: a1c3e5f7b9d2
Create Date: 2026-12-03 18:00:00.000000

``usage_limits.forecast_notified_month`` keeps the month the admins were
told the month's spend is heading past the cap, so it goes out once.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b2d4f6a8c0e3"
down_revision: str | None = "a1c3e5f7b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE usage_limits ADD COLUMN IF NOT EXISTS forecast_notified_month VARCHAR(7)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE usage_limits DROP COLUMN IF EXISTS forecast_notified_month")
