"""knowledge base: images, scans, audio and video (F19, paso 4)

Revision ID: e4a6c8e0b2d5
Revises: d8f0a2c4e6b9
Create Date: 2026-12-01 18:00:00.000000

``reader`` says which worker reads the file: the main one (text) or the
media one (OCR and Whisper, low priority). Existing documents are text.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e4a6c8e0b2d5"
down_revision: str | None = "d8f0a2c4e6b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_documents",
        sa.Column("reader", sa.String(16), nullable=False, server_default="text"),
    )
    op.add_column("knowledge_documents", sa.Column("duration_seconds", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("knowledge_documents", "duration_seconds")
    op.drop_column("knowledge_documents", "reader")
