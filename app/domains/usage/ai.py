"""AI usage per account (F6).

The OpenAI calls live in :mod:`app.core.llm`, which knows nothing about
accounts. A caller that does know marks the stretch of code with
:func:`ai_usage` (its session, the account and what the call is for); every
call inside records one :class:`UsageRecord` in that session, so it commits or
rolls back with the caller's work. Calls outside any scope are not recorded.

Prices: OpenAI list prices in USD per 1M tokens, standard tier, requests of up
to 272K input tokens, read on :data:`PRICES_CHECKED_ON` at
https://developers.openai.com/api/docs/pricing. Accounts pay their AI with
credits, so a call to OpenAI always has a cost: Ajustes → Instalación only takes
a model in the table, and any other that gets here (set in the environment) is
charged at the highest price in it.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.usage.models import KIND_AI, UsageRecord

log = logging.getLogger(__name__)

# model -> (input, cached input, input it writes to the cache, output), USD
# per 1M tokens. Up to gpt-5.5, writing costs the same as any other input.
PRICES_USD_PER_MILLION: dict[str, tuple[Decimal, Decimal, Decimal, Decimal]] = {
    "gpt-6-luna": (Decimal("0.10"), Decimal("0.01"), Decimal("0.125"), Decimal("0.50")),
    "gpt-5.5": (Decimal("5.00"), Decimal("0.50"), Decimal("5.00"), Decimal("30.00")),
    "gpt-5.4-mini": (Decimal("0.75"), Decimal("0.075"), Decimal("0.75"), Decimal("4.50")),
    "gpt-4o": (Decimal("2.50"), Decimal("1.25"), Decimal("2.50"), Decimal("10.00")),
    "text-embedding-3-small": (Decimal("0.02"), Decimal("0.02"), Decimal("0.02"), Decimal("0")),
}
PRICES_CHECKED_ON = "2026-12-24"
# The highest of each column, for a model that isn't in the table.
_HIGHEST: tuple[Decimal, ...] = tuple(
    max(column) for column in zip(*PRICES_USD_PER_MILLION.values(), strict=True)
)
# The ones that chat: an embedding writes nothing, so its output has no price.
CHAT_MODELS = tuple(name for name, (*_, out) in PRICES_USD_PER_MILLION.items() if out)
# A dated snapshot (``gpt-4o-2024-08-06``) bills like its family. Any other
# suffix is another model: ``gpt-5.5-pro`` costs six times ``gpt-5.5``.
_SNAPSHOT_DATE = re.compile(r"-\d{4}-\d{2}-\d{2}$")

_scope: ContextVar[tuple[AsyncSession, int, str] | None] = ContextVar(
    "ai_usage_scope", default=None
)


def ai_provider(model: str | None, provider: str | None = None) -> str:
    """Group an AI record under its provider family for the spend breakdown."""
    if provider in ("groq", "nvidia", "groq_nvidia"):
        return "groq_nvidia"
    if provider in ("openai", "gemini", "meta", "local", "jev"):
        return provider
    name = (model or "").strip().lower()
    if name.startswith("gemini"):
        return "gemini"
    if name.startswith("muse"):
        return "meta"
    if name.startswith(("jev", "laya")):
        return "jev"
    if name.startswith(("nvidia/", "groq/", "qwen/", "openai/gpt-oss", "whisper-large")):
        return "groq_nvidia"
    if name.startswith(("gpt-", "text-embedding-", "o1", "o3", "o4")):
        return "openai"
    return "local"


@contextmanager
def ai_usage(session: AsyncSession, account_id: int | None, purpose: str) -> Iterator[None]:
    """Record the AI calls made inside this block for ``account_id``."""
    if account_id is None:
        yield
        return
    token = _scope.set((session, account_id, purpose))
    try:
        yield
    finally:
        _scope.reset(token)


def price_of(model: str) -> tuple[Decimal, Decimal, Decimal, Decimal] | None:
    """OpenAI's prices for ``model``, or None when it isn't in the table."""
    return PRICES_USD_PER_MILLION.get(_SNAPSHOT_DATE.sub("", model))


def cost_of(
    model: str, *, input_tokens: int, cached_tokens: int, output_tokens: int, written_tokens: int = 0
) -> Decimal:
    """What a call to OpenAI cost, in USD: never None, never free. The input
    counts them all, the ``cached`` ones and the ones ``written`` to the cache."""
    prices = price_of(model)
    if prices is None:
        # ``error=`` is what the Guardian's daily report looks for.
        log.warning("usage.ai.no_price model=%s error=charged at the highest price", model)
    price_in, price_cached, price_written, price_out = prices or _HIGHEST
    fresh = max(input_tokens - cached_tokens - written_tokens, 0)
    total = (
        fresh * price_in
        + cached_tokens * price_cached
        + written_tokens * price_written
        + output_tokens * price_out
    )
    return (total / Decimal(1_000_000)).quantize(Decimal("0.000001"))


async def ai_budget_reached() -> bool:
    """Whether the account of the current scope reached its AI spend cap.
    False outside a scope or without a cap."""
    scope = _scope.get()
    if scope is None:
        return False
    from app.domains.usage.limits import limit_reached

    session, account_id, _ = scope
    return await limit_reached(session, account_id, KIND_AI)


def record_ai_call(
    model: str,
    usage: Any,
    *,
    provider: str | None = None,
    cost: Decimal | None = None,
    audio_seconds: int = 0,
) -> None:
    """Called by AI clients after each successful request with the response's
    ``usage`` block. A client of another ``provider`` says what the call
    ``cost`` (0 if it is free); with no ``cost`` it is OpenAI's, at its price.
    No-op outside an :func:`ai_usage` scope; never raises (spend tracking must
    not break a reply)."""
    scope = _scope.get()
    if scope is None or not isinstance(usage, dict):
        return
    session, account_id, purpose = scope
    if not isinstance(session, AsyncSession):
        return
    try:
        input_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
        if not isinstance(details, dict):
            details = {}
        cached = int(details.get("cached_tokens") or 0)
        if cost is None:
            provider = provider or "openai"
            cost = cost_of(
                model,
                input_tokens=input_tokens,
                cached_tokens=cached,
                output_tokens=output_tokens,
                written_tokens=int(details.get("cache_write_tokens") or 0),
            )
        session.add(
            UsageRecord(
                account_id=account_id,
                kind=KIND_AI,
                occurred_at=datetime.now(UTC),
                category=purpose,
                pricing_type=provider,
                model=model,
                input_tokens=input_tokens,
                cached_tokens=cached,
                output_tokens=output_tokens,
                audio_seconds=max(0, int(audio_seconds or 0)),
                cost=cost,
                currency="USD",
            )
        )
    except Exception:
        log.exception("usage.ai.record_failed model=%s", model)


__all__ = [
    "CHAT_MODELS",
    "PRICES_CHECKED_ON",
    "ai_budget_reached",
    "ai_provider",
    "ai_usage",
    "cost_of",
    "price_of",
    "record_ai_call",
]
