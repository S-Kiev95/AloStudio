"""How many minutes a day all of a website chat's visitors can talk to its AI.

Revision ID: 9fe047b97ce9
Revises: f0b2d4e6a8c1
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "9fe047b97ce9"
down_revision = "f0b2d4e6a8c1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("call_inbox_settings", sa.Column("daily_minutes", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("call_inbox_settings", "daily_minutes")
