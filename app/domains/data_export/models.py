"""An account's data export (F19, multitenant paso 5).

An administrator asks for it in Ajustes → Exportar datos; the worker writes
a ZIP with a CSV per table of the account and, when asked, its files
(:mod:`app.domains.data_export.contents`), and any administrator can
download it for seven days. The row stays after that, as a record of who
took the account's data and when.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlmodel import Field

from app.core.base_model import TimestampMixin

STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_READY = "ready"
STATUS_FAILED = "failed"
# The file is gone: its seven days went by, or an administrator deleted it.
STATUS_EXPIRED = "expired"
STATUSES = (STATUS_PENDING, STATUS_PROCESSING, STATUS_READY, STATUS_FAILED, STATUS_EXPIRED)
# Waiting for the worker or being written: one at a time per account.
IN_PROGRESS = (STATUS_PENDING, STATUS_PROCESSING)


class DataExport(TimestampMixin, table=True):
    __tablename__ = "data_exports"
    __table_args__ = (Index("ix_data_exports_account", "account_id", "id"),)

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
        )
    )
    requested_by_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    # With the files of conversations, documents and the media library, or
    # only the tables.
    include_files: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, server_default="false")
    )
    status: str = Field(
        default=STATUS_PENDING,
        sa_column=Column(String(16), nullable=False, server_default=STATUS_PENDING),
    )
    # Why it failed: a code the panel words in the reader's language
    # (``service.ERROR_*``).
    error: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    # The ZIP: the name it downloads with and where it is stored.
    filename: str | None = Field(default=None, sa_column=Column(String(255), nullable=True))
    file_url: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    size_bytes: int | None = Field(default=None, sa_column=Column(BigInteger, nullable=True))
    # Files that could not be copied (the README inside lists them).
    missing_files: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    started_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    finished_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    expires_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    downloads: int = Field(default=0, sa_column=Column(Integer, nullable=False, server_default="0"))
    last_downloaded_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    last_downloaded_by_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


__all__ = [
    "IN_PROGRESS",
    "STATUSES",
    "STATUS_EXPIRED",
    "STATUS_FAILED",
    "STATUS_PENDING",
    "STATUS_PROCESSING",
    "STATUS_READY",
    "DataExport",
]
