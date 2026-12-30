"""DTOs for billing endpoints (public plans catalog and checkout bodies)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PlanSlug = Literal["basic", "pro", "max"]


class KnowledgeLimitsDTO(BaseModel):
    """F19 knowledge base caps included in a plan."""

    documents: int = Field(ge=0)
    mb: int = Field(ge=0)
    minutes: int = Field(ge=0)


class PlanCatalogItemDTO(BaseModel):
    """One subscription tier shown on the public landing/pricing pages."""

    slug: PlanSlug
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
    writing_assist: bool
    ai_usage_cap_usd_cents: int = Field(ge=0)
    knowledge: KnowledgeLimitsDTO
    highlighted: bool = False


class ExtraUserDTO(BaseModel):
    """Extra user pricing policy (per additional seat above included_users)."""

    price_usd_cents: int = Field(ge=0)
    currency: str = "USD"
    interval: Literal["month"] = "month"
    note: str


class AiCreditsDTO(BaseModel):
    """Pay-as-you-go AI credits that extend any plan's monthly AI cap."""

    minimum_usd: float
    currency: str = "USD"
    expires: bool = False
    # Credits USD 1 buys, and the ones USD 1 of a plan's AI cap amounts to.
    per_usd_paid: int
    per_ai_usd: int
    # What a free trial includes.
    trial: int


class PublicPlansCatalogResponse(BaseModel):
    """Read-only catalog consumed by the landing and ``/precios`` pages."""

    model_config = ConfigDict(from_attributes=True)

    currency: str = "USD"
    plans: list[PlanCatalogItemDTO]
    extra_user: ExtraUserDTO
    ai_credits: AiCreditsDTO
    common_features: list[str]
