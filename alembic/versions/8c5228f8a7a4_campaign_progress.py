"""campaigns.progress: how far a mass send got (F5)

A one-off campaign no longer goes out in one tick: it is paced by the
daily limit Meta sets for the WhatsApp business portfolio and by the
time a worker tick may take. ``progress`` keeps how far it got
(``{total, sent, state, limit, resumes_at, updated_at}``); NULL means it
hasn't started.

Revision ID: 8c5228f8a7a4
Revises: e8a0c2e4f6b9
Create Date: 2026-12-08 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "8c5228f8a7a4"
down_revision: str | None = "e8a0c2e4f6b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("progress", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("campaigns", "progress")
