"""Instagram raffles (F20): people take part by commenting on a post.

Instagram only, on purpose: Meta counts a giveaway over WhatsApp as online
gambling and doesn't authorise it in Uruguay, so nothing here may announce,
collect or notify over WhatsApp.

The draw is reproducible. ``seed`` is picked after the raffle closes; each
person's ``ticket`` is sha256("{seed}:{participant}") and the entries are
ranked by it. Anyone with the exported list can compute it again.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field

from app.core.base_model import TimestampMixin

STATUS_OPEN = "open"
STATUS_DRAWING = "drawing"
STATUS_DRAWN = "drawn"


class InstagramRaffle(TimestampMixin, table=True):
    __tablename__ = "instagram_raffles"
    __table_args__ = (Index("ix_instagram_raffles_account_id", "account_id"),)

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    # SET NULL: the result outlives a disconnected account.
    channel_instagram_id: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger, ForeignKey("channel_instagram.id", ondelete="SET NULL"), nullable=True
        ),
    )
    ig_media_id: str = Field(sa_column=Column(String, nullable=False))
    # The account that published the post; its own comments don't take part.
    owner_username: str | None = Field(default=None, sa_column=Column(String, nullable=True))
    permalink: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    caption: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    title: str = Field(sa_column=Column(String(120), nullable=False))
    prize: str = Field(sa_column=Column(Text, nullable=False))
    terms: str = Field(sa_column=Column(Text, nullable=False))
    keyword: str | None = Field(default=None, sa_column=Column(String(64), nullable=True))
    winners: int = Field(
        default=1, sa_column=Column(Integer, nullable=False, server_default="1")
    )
    closes_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    status: str = Field(
        default=STATUS_OPEN,
        sa_column=Column(String(16), nullable=False, server_default=STATUS_OPEN),
    )
    draw_started_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    drawn_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    seed: str | None = Field(default=None, sa_column=Column(String(64), nullable=True))
    # Why the last attempt didn't draw; shown until the next one.
    error: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    user_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


class InstagramRaffleEntry(TimestampMixin, table=True):
    """One person in the draw. ``position`` 1 is the first drawn."""

    __tablename__ = "instagram_raffle_entries"
    __table_args__ = (
        UniqueConstraint(
            "raffle_id", "participant", name="uq_instagram_raffle_entries_participant"
        ),
        UniqueConstraint("raffle_id", "position", name="uq_instagram_raffle_entries_position"),
        Index("ix_instagram_raffle_entries_account_id", "account_id"),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
    )
    raffle_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("instagram_raffles.id", ondelete="CASCADE"), nullable=False
        ),
    )
    position: int = Field(sa_column=Column(Integer, nullable=False))
    participant: str = Field(sa_column=Column(String, nullable=False))
    ticket: str = Field(sa_column=Column(String(64), nullable=False))
    username: str | None = Field(default=None, sa_column=Column(String, nullable=True))
    ig_comment_id: str = Field(sa_column=Column(String, nullable=False))
    text: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    commented_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    discarded_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    discard_reason: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    public_replied_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    private_replied_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


__all__ = [
    "STATUS_DRAWING",
    "STATUS_DRAWN",
    "STATUS_OPEN",
    "InstagramRaffle",
    "InstagramRaffleEntry",
]
