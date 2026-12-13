"""DTOs for billing endpoints (public plans catalog and checkout bodies)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeLimitsDTO(BaseModel):
    """F19 knowledge base caps included in a plan."""

    documents: int = Field(ge=0)
    mb: int = Field(ge=0)
    minutes: int = Field(ge=0)


class PlanCatalogItemDTO(BaseModel):
    """One subscription tier shown on the public landing/pricing pages."""

    slug: Literal["basic", "pro", "max"]
    name: str
    tagline: str
    description: str
    price_usd_cents: int = Field(ge=0)
    currency: str = "USD"
    interval: Literal["month"] = "month"
    trial_days: int | None = None
    included_users: int = Field(ge=1)
    channels_scope: Literal["meta", "all"]
    inbox_channels: list[str]
    publishing_networks: list[str]
    whatsapp_calls: bool
    forecasts: bool
    ai_usage_cap_usd_cents: int = Field(ge=0)
    knowledge: KnowledgeLimitsDTO
    highlighted: bool = False


class ExtraUserDTO(BaseModel):
    """Extra user pricing policy (per additional seat above included_users)."""

    price_usd_cents: int | None = None
    currency: str = "USD"
    interval: Literal["month"] = "month"
    note: str


class CreditTierDTO(BaseModel):
    """One AI credit top-up tier (matches ``billing.service.CREDIT_TIERS``)."""

    from_usd: float
    share: float


class AiCreditsDTO(BaseModel):
    """Pay-as-you-go AI credits that extend any plan's monthly AI cap."""

    minimum_usd: float
    currency: str = "USD"
    expires: bool = False
    tiers: list[CreditTierDTO]


class PublicPlansCatalogResponse(BaseModel):
    """Read-only catalog consumed by the landing and ``/precios`` pages."""

    model_config = ConfigDict(from_attributes=True)

    currency: str = "USD"
    plans: list[PlanCatalogItemDTO]
    extra_user: ExtraUserDTO
    ai_credits: AiCreditsDTO
    common_features: list[str]
