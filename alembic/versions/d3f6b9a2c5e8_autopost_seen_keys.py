"""publishing_autoposts.seen_keys: every entry seen, not only the newest

With only the newest one kept, an entry deleted from the blog or with its
date changed sent older ones again. Starts from the one there was.

Revision ID: d3f6b9a2c5e8
Revises: c5e8a1d3f7b9
Create Date: 2026-12-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "d3f6b9a2c5e8"
down_revision = "c5e8a1d3f7b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "publishing_autoposts",
        sa.Column("seen_keys", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.execute(
        "UPDATE publishing_autoposts SET seen_keys = jsonb_build_array(last_item_key) "
        "WHERE last_item_key IS NOT NULL"
    )
    op.drop_column("publishing_autoposts", "last_item_key")


def downgrade() -> None:
    op.add_column("publishing_autoposts", sa.Column("last_item_key", sa.Text(), nullable=True))
    op.execute("UPDATE publishing_autoposts SET last_item_key = seen_keys ->> 0")
    op.drop_column("publishing_autoposts", "seen_keys")
