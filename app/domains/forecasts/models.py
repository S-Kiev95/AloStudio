"""One row per account, metric and subject: the latest forecast computed.

``points`` holds the predicted buckets from the first day not yet known:
``[{"t": unix seconds of the bucket start, "p10", "p50", "p90"}]``.
``status`` says whether the panel may show it (``ready``) or why not.

``subject`` is what the metric is about: ``""`` for the account itself
(its conversations), the channel id for a social network's figures.

``track`` keeps, for each of the last weeks, what was predicted the night
before for that day (``{"YYYY-MM-DD": {"p10", "p50", "p90", "base"}}``);
once the day is known, ``accuracy`` says how often the real value fell
inside the band and how far off the forecast and the baseline were.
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
# A social network channel's daily figures, as the analytics chart offers
# them; the metric is ``channel_<key>`` and the subject the channel id.
CHANNEL_SERIES_KEYS: tuple[str, ...] = ("reach", "views", "accounts_engaged", "follows")
CHANNEL_METRIC_PREFIX = "channel_"


def spend_metric(kind: str) -> str:
    """What an account spends a day on ``kind`` (``whatsapp`` or ``ai``, F6),
    predicted to the end of the month against its cap."""
    return f"spend_{kind}_daily"


STATUS_READY = "ready"
# Less than four weeks since the account's first conversation.
STATUS_NOT_ENOUGH_HISTORY = "not_enough_history"
# Too few conversations for a prediction to mean anything.
STATUS_LOW_VOLUME = "low_volume"
# Repeating the same week before predicted the recent past better.
STATUS_BASELINE_BETTER = "baseline_better"
# Computed long ago (the job stopped running): shown as not available.
STATUS_STALE = "stale"
# A social network channel that stopped reporting its figures days ago.
STATUS_NO_RECENT_DATA = "no_recent_data"

STEP_DAY = "day"
STEP_HOUR = "hour"


class Forecast(TimestampMixin, table=True):
    __tablename__ = "forecasts"
    __table_args__ = (
        UniqueConstraint(
            "account_id", "metric", "subject", name="uniq_forecasts_account_metric_subject"
        ),
    )

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    account_id: int = Field(
        sa_column=Column(BigInteger, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    )
    metric: str = Field(sa_column=Column(String(40), nullable=False))
    subject: str = Field(
        default="", sa_column=Column(String(40), nullable=False, server_default="")
    )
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
    # baseline's (the same week before). Both in units per bucket.
    model_error: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    baseline_error: float | None = Field(default=None, sa_column=Column(Float, nullable=True))
    model: str | None = Field(default=None, sa_column=Column(String(80), nullable=True))
    track: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSONB, nullable=False, server_default="{}")
    )
    # ``{"days", "in_band", "model_error", "baseline_error"}`` over the last
    # four weeks of known days; None until a day of the track is known.
    accuracy: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB, nullable=True))
    computed_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
