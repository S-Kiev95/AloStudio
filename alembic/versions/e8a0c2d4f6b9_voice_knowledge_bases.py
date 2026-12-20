"""F19: the knowledge bases the voice AI of each WhatsApp number searches.

Revision ID: e8a0c2d4f6b9
Revises: d6f8b0c2e4a7
Create Date: 2026-12-20
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "e8a0c2d4f6b9"
down_revision = "d6f8b0c2e4a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Null: all the bases the caller may read, as until now.
    op.add_column(
        "call_inbox_settings", sa.Column("ai_knowledge_base_ids", sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("call_inbox_settings", "ai_knowledge_base_ids")
