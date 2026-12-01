"""calls: the voice AI can pass a call to a person live (F7)

* ``calls.transferred_at`` — when the AI put the customer on hold for the
  agents; from then on an agent answers the voice process, not Meta.
* ``call_inbox_settings.ai_transfer`` — whether the inbox wants it (off
  until an administrator turns it on).

Both only add a nullable or defaulted column: no table rewrite.

Revision ID: e8a0c2d4f6b8
Revises: d6e8f0a2b4c6
Create Date: 2026-11-30 18:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e8a0c2d4f6b8"
down_revision: str | None = "d6e8f0a2b4c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("calls", sa.Column("transferred_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "call_inbox_settings",
        sa.Column("ai_transfer", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("call_inbox_settings", "ai_transfer")
    op.drop_column("calls", "transferred_at")
