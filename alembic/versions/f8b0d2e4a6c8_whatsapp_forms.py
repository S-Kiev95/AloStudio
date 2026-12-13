"""whatsapp_forms + whatsapp_form_responses: WhatsApp Flows (F20)

Revision ID: f8b0d2e4a6c8
Revises: e7a9c1d3f5b7
Create Date: 2026-12-12 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f8b0d2e4a6c8"
down_revision: str | None = "e7a9c1d3f5b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "whatsapp_forms",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("title", sa.String(64), nullable=False),
        sa.Column("intro", sa.Text(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("cta", sa.String(32), nullable=False),
        sa.Column("questions", postgresql.JSONB(), nullable=False),
        sa.Column("meta_flows", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
    )
    op.create_index("ix_whatsapp_forms_account_id", "whatsapp_forms", ["account_id"])
    op.create_index("ix_whatsapp_forms_key", "whatsapp_forms", ["key"], unique=True)
    op.create_table(
        "whatsapp_form_responses",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "form_id",
            sa.BigInteger(),
            sa.ForeignKey("whatsapp_forms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "contact_id",
            sa.BigInteger(),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("answers", postgresql.JSONB(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_whatsapp_form_responses_form_id", "whatsapp_form_responses", ["form_id"])
    op.create_index(
        "ix_whatsapp_form_responses_account_id", "whatsapp_form_responses", ["account_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_whatsapp_form_responses_account_id", table_name="whatsapp_form_responses")
    op.drop_index("ix_whatsapp_form_responses_form_id", table_name="whatsapp_form_responses")
    op.drop_table("whatsapp_form_responses")
    op.drop_index("ix_whatsapp_forms_key", table_name="whatsapp_forms")
    op.drop_index("ix_whatsapp_forms_account_id", table_name="whatsapp_forms")
    op.drop_table("whatsapp_forms")
