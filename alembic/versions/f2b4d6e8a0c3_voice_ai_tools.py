"""voice ai tools: the voice AI books and writes the CRM (agente-ia, paso 3)

Revision ID: f2b4d6e8a0c3
Revises: c2e4a6b8d0f1
Create Date: 2026-11-30 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f2b4d6e8a0c3"
down_revision: str | None = "c2e4a6b8d0f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "call_inbox_settings",
        sa.Column("ai_can_book", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("call_inbox_settings", sa.Column("ai_slot_minutes", sa.Integer(), nullable=True))
    op.add_column(
        "call_inbox_settings",
        sa.Column("ai_can_update_crm", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("call_inbox_settings", "ai_can_update_crm")
    op.drop_column("call_inbox_settings", "ai_slot_minutes")
    op.drop_column("call_inbox_settings", "ai_can_book")
