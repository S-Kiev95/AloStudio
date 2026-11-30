"""messages.transcript: what a message's voice notes say (F8)

Written by the transcription worker (``app.workers.transcription``). The
search reads it next to ``content`` with the same normalisation, so it gets
the same two indexes as ``content`` (``0f8e5a1c2b3d``). The column is
nullable without a default, so adding it does not rewrite the table; the
indexes are built ``CONCURRENTLY`` so incoming messages never wait.

Revision ID: d6e8f0a2b4c6
Revises: c3e5a7b9d1f2
Create Date: 2026-11-30 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d6e8f0a2b4c6"
down_revision: str | None = "c3e5a7b9d1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("transcript", sa.Text(), nullable=True))
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_messages_transcript_tsv "
            "ON messages USING gin "
            "(to_tsvector('spanish'::regconfig, alo_search_text(transcript)))"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_messages_transcript_trgm "
            "ON messages USING gin (alo_search_text(transcript) gin_trgm_ops)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_messages_transcript_trgm")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_messages_transcript_tsv")
    op.drop_column("messages", "transcript")
