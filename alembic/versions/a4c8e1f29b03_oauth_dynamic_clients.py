"""oauth: allow dynamic/CIMD public clients without an owning account

Revision ID: a4c8e1f29b03
Revises: f3a5c7e9b1d2
Create Date: 2026-11-28 14:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a4c8e1f29b03"
down_revision: str | None = "f3a5c7e9b1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "oauth_applications",
        "account_id",
        existing_type=sa.BigInteger(),
        nullable=True,
    )


def downgrade() -> None:
    op.execute("DELETE FROM oauth_applications WHERE account_id IS NULL")
    op.alter_column(
        "oauth_applications",
        "account_id",
        existing_type=sa.BigInteger(),
        nullable=False,
    )
