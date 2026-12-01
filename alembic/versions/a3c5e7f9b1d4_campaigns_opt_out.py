"""campaigns opt out: contacts that get no campaigns

Revision ID: a3c5e7f9b1d4
Revises: b4d6f8a0c2e5
Create Date: 2026-11-30 16:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a3c5e7f9b1d4"
down_revision: str | None = "b4d6f8a0c2e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # CTC got this column first through main, on top of c0b2a4e6f8a1; when
    # develop reached it, its base is stamped back there and every migration
    # in between runs, this one again: it must not fail on the column.
    op.execute(
        "ALTER TABLE contacts ADD COLUMN IF NOT EXISTS campaigns_opted_out_at "
        "TIMESTAMP WITH TIME ZONE"
    )


def downgrade() -> None:
    op.drop_column("contacts", "campaigns_opted_out_at")
