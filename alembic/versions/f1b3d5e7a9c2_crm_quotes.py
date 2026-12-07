"""crm quotes: presupuestos with their lines (F11)

Revision ID: f1b3d5e7a9c2
Revises: e7a9c1b3d5f8
Create Date: 2026-12-07 12:00:00.000000

``crm_quotes`` is a quote for a contact (usually for one opportunity),
numbered per account; ``crm_quote_items`` are its lines.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f1b3d5e7a9c2"
down_revision: str | None = "e7a9c1b3d5f8"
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
        "crm_quotes",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "account_id",
            sa.BigInteger(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "contact_id",
            sa.BigInteger(),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "opportunity_id",
            sa.BigInteger(),
            sa.ForeignKey("crm_opportunities.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("currency", sa.String(8), nullable=True),
        sa.Column("tax_percent", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
        sa.UniqueConstraint("account_id", "number", name="uq_crm_quotes_account_number"),
    )
    op.create_index("index_crm_quotes_on_opportunity_id", "crm_quotes", ["opportunity_id"])
    op.create_index("index_crm_quotes_on_contact_id", "crm_quotes", ["contact_id"])
    op.create_table(
        "crm_quote_items",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "quote_id",
            sa.BigInteger(),
            sa.ForeignKey("crm_quotes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount_percent", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
    )
    op.create_index("index_crm_quote_items_on_quote_id", "crm_quote_items", ["quote_id"])


def downgrade() -> None:
    op.drop_index("index_crm_quote_items_on_quote_id", table_name="crm_quote_items")
    op.drop_table("crm_quote_items")
    op.drop_index("index_crm_quotes_on_contact_id", table_name="crm_quotes")
    op.drop_index("index_crm_quotes_on_opportunity_id", table_name="crm_quotes")
    op.drop_table("crm_quotes")
