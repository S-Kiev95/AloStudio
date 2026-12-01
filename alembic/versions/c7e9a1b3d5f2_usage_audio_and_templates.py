"""usage records: audio seconds and whatsapp template name

Revision ID: c7e9a1b3d5f2
Revises: a3c5e7f9b1d4
Create Date: 2026-12-01 11:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c7e9a1b3d5f2"
down_revision: str | None = "a3c5e7f9b1d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE usage_records ADD COLUMN IF NOT EXISTS audio_seconds "
        "INTEGER NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE usage_records ADD COLUMN IF NOT EXISTS template_name VARCHAR(128)"
    )


def downgrade() -> None:
    op.drop_column("usage_records", "template_name")
    op.drop_column("usage_records", "audio_seconds")
