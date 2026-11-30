"""One row per account and metric: the latest forecast the worker computed.

``points`` holds the predicted buckets from the start of the day the job
ran: ``[{"t": unix seconds of the local bucket start, "p10", "p50", "p90"}]``.
``status`` says whether the panel may show it (``ready``) or why not.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from app.core.base_model import TimestampMixin

METRIC_CONVERSATIONS_DAILY = "conversations_daily"
METRIC_CONVERSATIONS_HOURLY = "conversations_hourly"

STATUS_READY = "ready"
# Less than four weeks since the account's first conversation.
STATUS_NOT_ENOUGH_HISTORY = "not_enough_history"
# Too few conversations for a prediction to mean anything.
STATUS_LOW_VOLUME = "low_volume"
# Repeating the same week before predicted the recent past better.
STATUS_BASELINE_BETTER = "baseline_better"
# Computed long ago (the job stopped running): shown as not available.
STATUS_STALE = "stale"

STEP_DAY = "day"
STEP_HOUR = "hour"


class Forecast(TimestampMixin, table=True):
    __tablename__ = "forecasts"
    __table_args__ = (
        UniqueConstraint("account_id", "metric", name="uniq_forecasts_account_metric"),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    )
    metric: str = Field(sa_column=Column(String(40), nullable=False))
    status: str = Field(sa_column=Column(String(24), nullable=False))
    step: str = Field(sa_column=Column(String(8), nullable=False))
    timezone: str = Field(sa_column=Column(String(64), nullable=False))
    points: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSONB, nullable=False, server_default="[]")
    )
    # Buckets of history the model saw (days or hours).
    history_points: int = Field(
        default=0, sa_column=Column(Integer, nullable=False, server_default="0")
    )
    # Mean absolute error on the recent past held out: the model's and the
    # baseline's (the same week before). Both in conversations per bucket.
    model_error: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    baseline_error: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    model: str | None = Field(default=None, sa_column=Column(String(80), nullable=True))
    computed_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
