"""Each account's subscription remembers when Polar wrote the last notice
applied to it, so one that arrives late doesn't undo a newer one.

Revision ID: b41c7d92e6f0
Revises: ce7aa026807c
Create Date: 2026-12-27
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "b41c7d92e6f0"
down_revision = "ce7aa026807c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "account_subscriptions",
        sa.Column("noticed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("account_subscriptions", "noticed_at")
