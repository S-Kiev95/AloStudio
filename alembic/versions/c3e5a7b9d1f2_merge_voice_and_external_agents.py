"""merge: the voice AI branch and «Traé tu agente»

``a7c9e1b3d5f6`` (voice AI + the inbox/token indexes, on ``feat/voz-gemini``
and already applied on staging) and ``b7d2f9e14c88`` (OAuth dynamic clients
and MCP security, in ``develop``) both come after ``f3a5c7e9b1d2``. A merge
rather than re-chaining, so a database already at either head only runs the
other side. Nothing to do here.

Revision ID: c3e5a7b9d1f2
Revises: a7c9e1b3d5f6, b7d2f9e14c88
Create Date: 2026-11-29 18:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "c3e5a7b9d1f2"
down_revision: tuple[str, ...] = ("a7c9e1b3d5f6", "b7d2f9e14c88")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
