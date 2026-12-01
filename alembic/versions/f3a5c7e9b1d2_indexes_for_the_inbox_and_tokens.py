"""indexes: the inbox page and a user's API token (audit of 2026-11-26)

Two lookups that read whole tables today, found by the panel performance
audit (``docs/auditoria-rendimiento-2026-11-26.md``, H8):

* ``access_tokens (owner_type, owner_id)``: loading a user (or bot) loads
  its token by owner, and the table only had indexes on ``id`` and
  ``token``. On staging, 170,653 sequential scans and no index scan.
* ``conversations (account_id, status, last_activity_at DESC)``: every page
  of the inbox is "this account, this status, newest activity first,
  25". The existing indexes filter by account and status but leave the
  sort to a full read of the matching rows.

Created ``CONCURRENTLY`` so neither table is locked while they build (as
the message search indexes, ``0f8e5a1c2b3d``); ``IF NOT EXISTS`` so a
retry after a failed build is harmless. Additive only: nothing reads the
names, and the downgrade drops them the same way.

Revision ID: f3a5c7e9b1d2
Revises: d9f1b3c5e7a2
Create Date: 2026-11-28 18:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "f3a5c7e9b1d2"
down_revision: str | None = "d9f1b3c5e7a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_access_tokens_owner "
            "ON access_tokens (owner_type, owner_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
            "ix_conversations_account_status_activity "
            "ON conversations (account_id, status, last_activity_at DESC)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS ix_conversations_account_status_activity"
        )
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_access_tokens_owner")
