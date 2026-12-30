"""flow_runs.pending: every button gets its answer, and no wait is lost (F25)

Revision ID: b5d8f1c3e6a9
Revises: a4c7e0b2d5f8
Create Date: 2026-12-30 01:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b5d8f1c3e6a9"
down_revision: str | None = "a4c7e0b2d5f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "flow_runs",
        sa.Column("pending", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    # The ones half way through a block or a wait don't say what follows.
    op.execute(
        "UPDATE flow_runs SET status = 'ended', reason = 'stopped', resume_at = NULL "
        "WHERE status IN ('running', 'sleeping')"
    )


def downgrade() -> None:
    op.drop_column("flow_runs", "pending")
