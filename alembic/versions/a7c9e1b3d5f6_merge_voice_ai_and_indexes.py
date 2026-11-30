"""merge: the voice AI columns and the inbox/token indexes

Both left ``d9f1b3c5e7a2``: the voice AI (``e2b4d6f8a0c1``, F7 paso 3, on
``feat/voz-gemini``) and the audit's indexes (``f3a5c7e9b1d2``, already in
``develop``). A merge rather than re-chaining one after the other: a
database that already ran the voice AI migration (staging) would otherwise
skip the indexes, since Alembic only walks forward from the revision it is
at. Nothing to do here.

Revision ID: a7c9e1b3d5f6
Revises: e2b4d6f8a0c1, f3a5c7e9b1d2
Create Date: 2026-11-28 18:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "a7c9e1b3d5f6"
down_revision: tuple[str, ...] = ("e2b4d6f8a0c1", "f3a5c7e9b1d2")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
