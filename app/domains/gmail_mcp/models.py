"""The Gmail an account connected for its Agent (F24)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, String
from sqlmodel import Field

from app.core.base_model import TimestampMixin
from app.core.encrypted import EncryptedString

ACCESS_READ = "read"
ACCESS_WRITE = "write"


class GmailMcpLink(TimestampMixin, table=True):
    """One per account: the refresh token Google gave when an administrator
    connected the company's Gmail."""

    __tablename__ = "gmail_mcp_links"

    account_id: int = Field(
        sa_column=Column(
            BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
        )
    )
    google_email: str | None = Field(default=None, sa_column=Column(String, nullable=True))
    refresh_token: str = Field(sa_column=Column(EncryptedString("gmail-mcp"), nullable=False))
    # ``read`` searches and reads; ``write`` also drafts, labels and sends.
    access: str = Field(sa_column=Column(String(8), nullable=False))
    connected_by_id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    # When Google stopped accepting the token (they took the access away from
    # their Google account, or it expired). A week later it is forgotten.
    revoked_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


__all__ = ["ACCESS_READ", "ACCESS_WRITE", "GmailMcpLink"]
