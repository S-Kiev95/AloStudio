"""messages.image_text: the text read in a message's images (F8)

Written by the media worker (``app.workers.transcription``) with OCR. The
search reads it next to ``content`` and ``transcript`` with the same
normalisation, so it gets the same two indexes as they do (``0f8e5a1c2b3d``,
``d6e8f0a2b4c6``). The column is nullable without a default, so adding it
does not rewrite the table; the indexes are built ``CONCURRENTLY`` so
incoming messages never wait.

Revision ID: c4e6a8b0d2f5
Revises: b2d4f6a8c0e3
Create Date: 2026-12-04 21:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4e6a8b0d2f5"
down_revision: str | None = "b2d4f6a8c0e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("image_text", sa.Text(), nullable=True))
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_messages_image_text_tsv "
            "ON messages USING gin "
            "(to_tsvector('spanish'::regconfig, alo_search_text(image_text)))"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_messages_image_text_trgm "
            "ON messages USING gin (alo_search_text(image_text) gin_trgm_ops)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_messages_image_text_trgm")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_messages_image_text_tsv")
    op.drop_column("messages", "image_text")
