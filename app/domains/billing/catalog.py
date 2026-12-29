"""Single source of truth for AloStudio's multitenant plans (F2 and F19).

Both the public pricing endpoint (``GET /api/v1/billing/plans/public``) and
the Polar provisioning script (``ops/polar/sync_polar_products.py``) read
from here, so prices, included users, AI caps and knowledge-base caps never
drift across files.

Note on Polar runtime enforcement:
  Active subscriptions enforce limits from the Polar product's ``metadata``
  copied into ``account_subscriptions.plan_features`` by webhooks (see
  ``app/domains/billing/service.py``). Every metadata key emitted by
  :meth:`PlanSpec.to_polar_metadata` matches the exact keys read there.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Literal

from app.domains.billing.schemas import (
    AiCreditsDTO,
    ExtraUserDTO,
    KnowledgeLimitsDTO,
    PlanCatalogItemDTO,
    PublicPlansCatalogResponse,
)
from app.domains.billing.service import (
    CREDIT_MINIMUM_CENTS,
    CREDIT_SHARE,
    CREDITS_PER_AI_USD,
    TRIAL_CAP,
)

# ---------------------------------------------------------------------------
# Extra user pricing (configurable in one place)
# ---------------------------------------------------------------------------
# The owner decided every plan includes 5 users and extra users are billed
# per unit/month, with the exact unit price still pending definition.
# Set an integer in USD cents here (e.g. 400 for USD 4/mes) or via the
# ``ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS`` environment variable once defined.
EXTRA_USER_PRICE_USD_CENTS: int | None = None

INCLUDED_USERS_PER_PLAN = 5

META_INBOX_CHANNELS: tuple[str, ...] = (
    "WhatsApp Cloud API",
    "Instagram",
    "Facebook Messenger",
    "Correo",
    "Chat web",
    "API",
)

ALL_INBOX_CHANNELS: tuple[str, ...] = (
    *META_INBOX_CHANNELS,
    "Telegram",
    "SMS",
)

META_PUBLISHING_NETWORKS: tuple[str, ...] = (
    "Facebook",
    "Instagram",
    "Threads",
)

ALL_PUBLISHING_NETWORKS: tuple[str, ...] = (
    *META_PUBLISHING_NETWORKS,
    "YouTube",
    "TikTok",
    "LinkedIn",
    "X",
    "Telegram",
    "Discord",
    "Slack",
)

COMMON_PLAN_FEATURES: tuple[str, ...] = (
    "5 usuarios incluidos (administradores y operadores)",
    "Bandeja unificada con equipos, etiquetas, respuestas rápidas y notas privadas",
    "WhatsApp Cloud API con coexistencia por QR, plantillas, campañas, encuestas y formularios",
    "CRM completo: contactos, empresas, agenda con Google Calendar, tareas, oportunidades, presupuestos y cobranzas",
    "IA para atención en chat y agente de IA en el panel",
    "Base de conocimiento (PDF, Office, imágenes con OCR, audio y video) con permisos por cliente y equipo",
    "Conector «Traé tu agente» por MCP y OAuth (Claude, ChatGPT, Codex, Copilot) y exportación de datos en ZIP",
    "Reportes descargables en CSV/Excel y control de gastos con topes mensuales",
)


@dataclass(frozen=True, slots=True)
class KnowledgeLimitsSpec:
    documents: int
    mb: int
    minutes: int


@dataclass(frozen=True, slots=True)
class PlanSpec:
    slug: Literal["basic", "pro", "max"]
    name: str
    tagline: str
    description: str
    price_usd_cents: int
    trial_days: int | None
    included_users: int
    channels_scope: Literal["meta", "all"]
    whatsapp_calls: bool
    forecasts: bool
    ai_usage_cap_usd_cents: int
    knowledge: KnowledgeLimitsSpec
    # Gmail for the Agent (F24). On trial: the plans page doesn't say it yet.
    gmail_mcp: bool = False
    # AI help while writing (F17): the most expensive plan only (owner, 2026-12-28).
    writing_assist: bool = False
    highlighted: bool = False

    def to_polar_metadata(self) -> dict[str, str | int | bool]:
        """Exact metadata keys read by ``app.domains.billing.service``."""
        return {
            "kind": "plan",
            "plan": self.slug,
            "channels": self.channels_scope,
            "whatsapp_calls": self.whatsapp_calls,
            "forecasts": self.forecasts,
            "gmail_mcp": self.gmail_mcp,
            "writing_assist": self.writing_assist,
            "usage_cap_usd_cents": self.ai_usage_cap_usd_cents,
            "included_users": self.included_users,
            "knowledge_documents": self.knowledge.documents,
            "knowledge_mb": self.knowledge.mb,
            "knowledge_minutes": self.knowledge.minutes,
        }

    def to_dto(self) -> PlanCatalogItemDTO:
        is_meta = self.channels_scope == "meta"
        return PlanCatalogItemDTO(
            slug=self.slug,
            name=self.name,
            tagline=self.tagline,
            description=self.description,
            price_usd_cents=self.price_usd_cents,
            currency="USD",
            interval="month",
            trial_days=self.trial_days,
            included_users=self.included_users,
            channels_scope=self.channels_scope,
            inbox_channels=list(META_INBOX_CHANNELS if is_meta else ALL_INBOX_CHANNELS),
            publishing_networks=list(
                META_PUBLISHING_NETWORKS if is_meta else ALL_PUBLISHING_NETWORKS
            ),
            whatsapp_calls=self.whatsapp_calls,
            forecasts=self.forecasts,
            writing_assist=self.writing_assist,
            ai_usage_cap_usd_cents=self.ai_usage_cap_usd_cents,
            knowledge=KnowledgeLimitsDTO(
                documents=self.knowledge.documents,
                mb=self.knowledge.mb,
                minutes=self.knowledge.minutes,
            ),
            highlighted=self.highlighted,
        )


PLAN_CATALOG: tuple[PlanSpec, ...] = (
    PlanSpec(
        slug="basic",
        name="Basic",
        tagline="Para ordenar tus canales de Meta, correo y chat web",
        description=(
            "Bandeja unificada y publicación para las redes de Meta (WhatsApp, "
            "Instagram, Facebook y Threads), además de correo, chat web y API. "
            "Incluye 5 usuarios, CRM, 4.000 créditos de IA por mes (2.000 durante la prueba) y Base de conocimiento."
        ),
        price_usd_cents=3000,
        trial_days=30,
        included_users=INCLUDED_USERS_PER_PLAN,
        channels_scope="meta",
        whatsapp_calls=False,
        forecasts=False,
        ai_usage_cap_usd_cents=200,
        knowledge=KnowledgeLimitsSpec(documents=50, mb=200, minutes=60),
    ),
    PlanSpec(
        slug="pro",
        name="Pro",
        tagline="Todas las redes, más IA, predicciones y mayor capacidad",
        description=(
            "Todo lo de Basic más el resto de los canales y redes (Telegram, SMS, "
            "YouTube, TikTok, LinkedIn, X, Discord y Slack), predicciones con ML, "
            "12.000 créditos de IA por mes (2.000 durante la prueba) y mayor Base de conocimiento."
        ),
        price_usd_cents=6000,
        trial_days=30,
        included_users=INCLUDED_USERS_PER_PLAN,
        channels_scope="all",
        whatsapp_calls=False,
        forecasts=True,
        ai_usage_cap_usd_cents=600,
        knowledge=KnowledgeLimitsSpec(documents=300, mb=1024, minutes=300),
        gmail_mcp=True,
        highlighted=True,
    ),
    PlanSpec(
        slug="max",
        name="Max",
        tagline="Operación completa con llamadas de WhatsApp e IA de voz",
        description=(
            "Todo lo de Pro más llamadas de WhatsApp desde el navegador (con "
            "atención por IA de voz, grabación y resumen), ayuda de IA al escribir, "
            "30.000 créditos de IA por mes y la mayor Base de conocimiento."
        ),
        price_usd_cents=12000,
        trial_days=None,
        included_users=INCLUDED_USERS_PER_PLAN,
        channels_scope="all",
        whatsapp_calls=True,
        forecasts=True,
        ai_usage_cap_usd_cents=1500,
        knowledge=KnowledgeLimitsSpec(documents=1000, mb=3072, minutes=600),
        gmail_mcp=True,
        writing_assist=True,
    ),
)

AI_CREDITS_PRODUCT: dict[str, Any] = {
    "name": "Créditos de IA",
    "description": (
        "Saldo prepago de IA para seguir operando cuando se terminan los créditos "
        "del plan. Cada USD son 1.000 créditos. Monto libre desde USD 5, sin vencimiento."
    ),
    "minimum_amount_cents": CREDIT_MINIMUM_CENTS,
    "preset_amount_cents": 2000,
    "currency": "usd",
    "metadata": {"kind": "ai_credits"},
}

EXTRA_USER_PRODUCT: dict[str, Any] = {
    "name": "Usuario extra",
    "description": (
        "Usuario adicional (administrador u operador) por encima de los "
        f"{INCLUDED_USERS_PER_PLAN} incluidos en el plan mensual."
    ),
    "currency": "usd",
    "metadata": {
        "kind": "extra_user",
        "included_users_base": INCLUDED_USERS_PER_PLAN,
    },
}


def resolve_extra_user_price_cents() -> int | None:
    """Return the configured extra-user unit price in USD cents, or None if not set yet."""
    raw = os.getenv("ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS", "").strip()
    if raw:
        try:
            parsed = int(raw)
        except ValueError:
            parsed = 0
        if parsed > 0:
            return parsed
    return EXTRA_USER_PRICE_USD_CENTS


def get_public_plans_catalog() -> PublicPlansCatalogResponse:
    """Build the read-only public plans catalog DTO."""
    extra_cents = resolve_extra_user_price_cents()
    return PublicPlansCatalogResponse(
        currency="USD",
        plans=[plan.to_dto() for plan in PLAN_CATALOG],
        extra_user=ExtraUserDTO(
            price_usd_cents=extra_cents,
            currency="USD",
            interval="month",
            note=(
                "Cada plan incluye 5 usuarios (administradores y operadores; los bots, "
                "la IA y los tokens MCP no consumen lugares). Si tu equipo crece, podés "
                "sumar usuarios adicionales por mes."
            ),
        ),
        ai_credits=AiCreditsDTO(
            minimum_usd=CREDIT_MINIMUM_CENTS / 100,
            currency="USD",
            expires=False,
            per_usd_paid=int(CREDITS_PER_AI_USD * CREDIT_SHARE),
            per_ai_usd=CREDITS_PER_AI_USD,
            trial=int(TRIAL_CAP * CREDITS_PER_AI_USD),
        ),
        common_features=list(COMMON_PLAN_FEATURES),
    )


__all__ = [
    "AI_CREDITS_PRODUCT",
    "ALL_INBOX_CHANNELS",
    "ALL_PUBLISHING_NETWORKS",
    "COMMON_PLAN_FEATURES",
    "EXTRA_USER_PRICE_USD_CENTS",
    "EXTRA_USER_PRODUCT",
    "INCLUDED_USERS_PER_PLAN",
    "META_INBOX_CHANNELS",
    "META_PUBLISHING_NETWORKS",
    "PLAN_CATALOG",
    "KnowledgeLimitsSpec",
    "PlanSpec",
    "get_public_plans_catalog",
    "resolve_extra_user_price_cents",
]
