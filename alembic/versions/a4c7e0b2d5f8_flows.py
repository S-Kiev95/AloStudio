"""flows, flow_versions, flow_runs, flow_steps + instagram_comment_sends (F25)

Revision ID: a4c7e0b2d5f8
Revises: d3f6b9a2c5e8
Create Date: 2026-12-28 23:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a4c7e0b2d5f8"
down_revision: str | None = "d3f6b9a2c5e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id() -> sa.Column:
    return sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True)


def _ref(
    name: str, target: str, *, ondelete: str = "CASCADE", nullable: bool = False
) -> sa.Column:
    return sa.Column(
        name, sa.BigInteger(), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable
    )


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
        "flows",
        _id(),
        _ref("account_id", "accounts.id"),
        _ref("inbox_id", "inboxes.id", ondelete="SET NULL", nullable=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
        sa.Column("draft", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=True),
        sa.Column("next_media_id", sa.String(64), nullable=True),
        _ref("user_id", "users.id", ondelete="SET NULL", nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_flows_account_id", "flows", ["account_id"])
    op.create_index("ix_flows_inbox_id", "flows", ["inbox_id"])

    op.create_table(
        "flow_versions",
        _id(),
        _ref("account_id", "accounts.id"),
        _ref("flow_id", "flows.id"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("graph", postgresql.JSONB(), nullable=False),
        _ref("user_id", "users.id", ondelete="SET NULL", nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("flow_id", "number", name="uq_flow_versions_flow_number"),
    )
    op.create_index("ix_flow_versions_account_id", "flow_versions", ["account_id"])

    op.create_table(
        "flow_runs",
        _id(),
        _ref("account_id", "accounts.id"),
        _ref("flow_id", "flows.id"),
        _ref("version_id", "flow_versions.id"),
        _ref("contact_id", "contacts.id", nullable=True),
        _ref("conversation_id", "conversations.id", nullable=True),
        _ref("comment_id", "instagram_comments.id", ondelete="SET NULL", nullable=True),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("reason", sa.String(10), nullable=True),
        sa.Column("node_id", sa.String(32), nullable=True),
        sa.Column("resume_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("steps", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
    )
    op.create_index("ix_flow_runs_account_id", "flow_runs", ["account_id"])
    op.create_index("ix_flow_runs_flow_contact", "flow_runs", ["flow_id", "contact_id"])
    op.create_index("ix_flow_runs_contact_id", "flow_runs", ["contact_id"])
    op.create_index("ix_flow_runs_comment_id", "flow_runs", ["comment_id"])
    op.create_index("ix_flow_runs_conversation_id", "flow_runs", ["conversation_id"])
    op.create_index(
        "uq_flow_runs_one_per_conversation",
        "flow_runs",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'ended'"),
    )
    op.create_index(
        "ix_flow_runs_resume_at",
        "flow_runs",
        ["resume_at"],
        postgresql_where=sa.text("resume_at IS NOT NULL"),
    )

    op.create_table(
        "flow_steps",
        _id(),
        _ref("account_id", "accounts.id"),
        _ref("run_id", "flow_runs.id"),
        sa.Column("node_id", sa.String(32), nullable=False),
        sa.Column("port", sa.String(32), nullable=True),
        _ref("message_id", "messages.id", ondelete="SET NULL", nullable=True),
        _ref("parent_id", "flow_steps.id", nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_flow_steps_account_id", "flow_steps", ["account_id"])
    op.create_index("ix_flow_steps_run_id", "flow_steps", ["run_id"])
    op.create_index("ix_flow_steps_message_id", "flow_steps", ["message_id"])
    op.create_index(
        "uq_flow_steps_tap",
        "flow_steps",
        ["parent_id", "port"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )

    op.create_table(
        "instagram_comment_sends",
        _id(),
        _ref("account_id", "accounts.id"),
        _ref("channel_instagram_id", "channel_instagram.id"),
        _ref("comment_id", "instagram_comments.id"),
        sa.Column("delivery", sa.String(10), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        _ref("flow_step_id", "flow_steps.id", nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("comment_id", "delivery", name="uq_instagram_comment_sends_delivery"),
    )
    op.create_index(
        "ix_instagram_comment_sends_account_id", "instagram_comment_sends", ["account_id"]
    )
    op.create_index(
        "ix_instagram_comment_sends_channel_sent",
        "instagram_comment_sends",
        ["channel_instagram_id", "sent_at"],
    )
    op.create_index(
        "ix_instagram_comment_sends_next_attempt",
        "instagram_comment_sends",
        ["next_attempt_at"],
        postgresql_where=sa.text("next_attempt_at IS NOT NULL"),
    )
    op.create_index(
        "ix_instagram_comment_sends_flow_step_id", "instagram_comment_sends", ["flow_step_id"]
    )


def downgrade() -> None:
    for table in (
        "instagram_comment_sends",
        "flow_steps",
        "flow_runs",
        "flow_versions",
        "flows",
    ):
        op.drop_table(table)
