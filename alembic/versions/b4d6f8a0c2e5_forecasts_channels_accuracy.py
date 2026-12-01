"""forecasts: social network channels and accuracy tracking (F18)

Revision ID: b4d6f8a0c2e5
Revises: a3c5e7b9d1f4
Create Date: 2026-11-30 22:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b4d6f8a0c2e5"
down_revision: str | None = "a3c5e7b9d1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "forecasts", sa.Column("subject", sa.String(40), nullable=False, server_default="")
    )
    op.add_column(
        "forecasts",
        sa.Column("track", postgresql.JSONB(), nullable=False, server_default="{}"),
    )
    op.add_column("forecasts", sa.Column("accuracy", postgresql.JSONB(), nullable=True))
    op.drop_constraint("uniq_forecasts_account_metric", "forecasts", type_="unique")
    op.create_unique_constraint(
        "uniq_forecasts_account_metric_subject", "forecasts", ["account_id", "metric", "subject"]
    )


def downgrade() -> None:
    op.execute("DELETE FROM forecasts WHERE subject <> ''")
    op.drop_constraint("uniq_forecasts_account_metric_subject", "forecasts", type_="unique")
    op.create_unique_constraint(
        "uniq_forecasts_account_metric", "forecasts", ["account_id", "metric"]
    )
    op.drop_column("forecasts", "accuracy")
    op.drop_column("forecasts", "track")
    op.drop_column("forecasts", "subject")
