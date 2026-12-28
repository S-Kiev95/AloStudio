"""installation_configs.serialized_value: encrypt the stored values

The column stays JSONB but now holds ``{"_enc": "<Fernet token>"}``
(``app.core.encrypted.EncryptedJSON``). This rewrites the rows saved in
plain text. The model reads both forms, but the code before it only the
plain one: run this once the new code is up. Downgrade writes them back in
plain text.

Revision ID: c5e8a1d3f7b9
Revises: b41c7d92e6f0
Create Date: 2026-12-28
"""

from __future__ import annotations

import json

import sqlalchemy as sa

from alembic import op
from app.core.encrypted import is_sealed, seal, unseal

revision = "c5e8a1d3f7b9"
down_revision = "b41c7d92e6f0"
branch_labels = None
depends_on = None

PURPOSE = "installation-configs"
SELECT = sa.text("SELECT id, serialized_value FROM installation_configs")
UPDATE = sa.text(
    "UPDATE installation_configs SET serialized_value = CAST(:value AS jsonb) WHERE id = :id"
)


def upgrade() -> None:
    bind = op.get_bind()
    for row in bind.execute(SELECT).all():
        if row.serialized_value and not is_sealed(row.serialized_value):
            sealed = seal(PURPOSE, row.serialized_value)
            bind.execute(UPDATE, {"id": row.id, "value": json.dumps(sealed)})


def downgrade() -> None:
    bind = op.get_bind()
    for row in bind.execute(SELECT).all():
        if is_sealed(row.serialized_value):
            plain = unseal(PURPOSE, row.serialized_value)
            bind.execute(UPDATE, {"id": row.id, "value": json.dumps(plain)})
