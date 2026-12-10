"""Inbox channels: encrypt the stored tokens and passwords (F3)

Access tokens, passwords and API keys of the inbox channels are stored as
``enc:<Fernet token>`` (``app.core.encrypted.EncryptedString``); in
``provider_config`` only the secret keys are (``EncryptedKeysJSON``), so
webhooks can still find a channel by ``phone_number_id``. This rewrites the
values saved in plain text; the models read both forms, so it can run before
or after the new code. Downgrade writes them back in plain text.

Telegram's ``bot_token`` stays plain: its webhook finds the channel by it.

Revision ID: b4d6f8a0c2e3
Revises: a3c5e7f9b1d2
Create Date: 2026-12-10 19:00:00.000000
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any

import sqlalchemy as sa

from alembic import op
from app.core.encrypted import seal_keys, seal_str, unseal_keys, unseal_str

revision: str = "b4d6f8a0c2e3"
down_revision: str | None = "a3c5e7f9b1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The same values as app.domains.inboxes.models, copied so this migration
# keeps working if the model changes.
PURPOSE = "inbox-credentials"
TEXT_COLUMNS = {
    "channel_facebook_pages": ("page_access_token", "user_access_token"),
    "channel_instagram": ("access_token",),
    "channel_twilio_sms": ("auth_token",),
    "channel_email": ("imap_password", "smtp_password"),
}
CONFIG_KEYS = {
    "channel_whatsapp": ("api_key", "verification_pin"),
    "channel_sms": ("api_token", "api_secret", "webhook_pass"),
}


def _text_columns(change: Callable[[str, str | None], str | None]) -> None:
    bind = op.get_bind()
    for table, columns in TEXT_COLUMNS.items():
        for column in columns:
            rows = bind.execute(sa.text(f"SELECT id, {column} AS v FROM {table}")).all()
            for row in rows:
                new = change(PURPOSE, row.v)
                if new != row.v:
                    bind.execute(
                        sa.text(f"UPDATE {table} SET {column} = :v WHERE id = :id"),
                        {"id": row.id, "v": new},
                    )


def _configs(
    change: Callable[[str, tuple[str, ...], dict[str, Any]], dict[str, Any]],
) -> None:
    bind = op.get_bind()
    for table, keys in CONFIG_KEYS.items():
        rows = bind.execute(sa.text(f"SELECT id, provider_config AS v FROM {table}")).all()
        for row in rows:
            if not isinstance(row.v, dict):
                continue
            new = change(PURPOSE, keys, row.v)
            if new != row.v:
                bind.execute(
                    sa.text(
                        f"UPDATE {table} SET provider_config = CAST(:v AS jsonb) WHERE id = :id"
                    ),
                    {"id": row.id, "v": json.dumps(new)},
                )


def _seal(purpose: str, value: str | None) -> str | None:
    return None if value is None else seal_str(purpose, value)


def upgrade() -> None:
    _text_columns(_seal)
    _configs(seal_keys)


def downgrade() -> None:
    _text_columns(unseal_str)
    _configs(unseal_keys)
