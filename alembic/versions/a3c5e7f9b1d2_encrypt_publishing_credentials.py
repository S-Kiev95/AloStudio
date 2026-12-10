"""publishing_channels.credentials: encrypt the stored tokens (F3)

The column stays JSONB but now holds ``{"_enc": "<Fernet token>"}``
(``app.core.encrypted.EncryptedJSON``). This rewrites the rows saved in
plain text; the model reads both forms, so it can run before or after the
new code. Downgrade writes them back in plain text.

Revision ID: a3c5e7f9b1d2
Revises: 8c5228f8a7a4
Create Date: 2026-12-10 12:00:00.000000
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.encrypted import is_sealed, seal, unseal

revision: str = "a3c5e7f9b1d2"
down_revision: str | None = "8c5228f8a7a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PURPOSE = "publishing-credentials"
UPDATE = sa.text(
    "UPDATE publishing_channels SET credentials = CAST(:value AS jsonb) WHERE id = :id"
)


def _rows() -> list[tuple[int, object]]:
    bind = op.get_bind()
    return [
        (row.id, row.credentials)
        for row in bind.execute(sa.text("SELECT id, credentials FROM publishing_channels"))
    ]


def upgrade() -> None:
    bind = op.get_bind()
    for channel_id, stored in _rows():
        if not stored or is_sealed(stored):
            continue
        bind.execute(UPDATE, {"id": channel_id, "value": json.dumps(seal(PURPOSE, dict(stored)))})


def downgrade() -> None:
    bind = op.get_bind()
    for channel_id, stored in _rows():
        if not is_sealed(stored):
            continue
        bind.execute(UPDATE, {"id": channel_id, "value": json.dumps(unseal(PURPOSE, stored))})
