#!/usr/bin/env python3
"""Sincroniza los productos y precios de AloStudio en Polar (F2 y F19).

Lee los planes, topes de IA y topes de Base de conocimiento desde la fuente
única ``app.domains.billing.catalog`` y crea o actualiza de forma idempotente:

  - Planes recurrentes mensuales: Basic, Pro y Max (con metadata de topes F2/F19).
  - Producto de pago único «Créditos de IA» (``kind: ai_credits``).
  - Producto recurrente por unidad «Usuario extra» (``kind: extra_user``), si
    se pasa el precio por unidad (``--extra-user-price-usd`` o
    ``ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS``).

Uso:
  # Ver qué haría sin tocar Polar (incluso sin token):
  uv run python ops/polar/sync_polar_products.py --dry-run

  # Ver el diff real contra Polar producción sin modificar nada:
  POLAR_ACCESS_TOKEN=polar_oat_... uv run python ops/polar/sync_polar_products.py --dry-run

  # Aplicar en Polar producción (con precio de usuario extra opcional):
  POLAR_ACCESS_TOKEN=polar_oat_... uv run python ops/polar/sync_polar_products.py \\
      --server production --extra-user-price-usd 4
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx

# Permitir correr el script directamente (`python ops/polar/sync_polar_products.py`)
# desde cualquier carpeta dentro del repo.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.domains.billing.catalog import (  # noqa: E402
    AI_CREDITS_PRODUCT,
    EXTRA_USER_PRODUCT,
    PLAN_CATALOG,
    PlanSpec,
    resolve_extra_user_price_cents,
)

POLAR_API_BASES: dict[str, str] = {
    "production": "https://api.polar.sh/v1",
    "sandbox": "https://sandbox-api.polar.sh/v1",
}


@dataclass(frozen=True, slots=True)
class DesiredProduct:
    key: str
    match_field: str
    match_value: str
    name: str
    description: str
    recurring_interval: str | None
    trial_interval: str | None
    trial_interval_count: int | None
    metadata: dict[str, str | int | bool]
    price: dict[str, Any]
    fallback_name_match: bool = False


@dataclass(frozen=True, slots=True)
class SyncResult:
    key: str
    name: str
    action: str  # CREATE | UPDATE | UNCHANGED | SKIPPED
    product_id: str | None
    price_ids: tuple[str, ...]
    reason: str = ""
    payload: dict[str, Any] | None = None


def parse_usd_to_cents(raw: str) -> int:
    try:
        dec = Decimal(raw.strip())
    except InvalidOperation as exc:
        raise ValueError(f"Monto USD inválido: {raw!r}") from exc
    if not dec.is_finite() or dec <= 0:
        raise ValueError(f"El monto USD debe ser mayor a 0: {raw!r}")
    return int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _plan_to_desired(plan: PlanSpec) -> DesiredProduct:
    return DesiredProduct(
        key=f"plan:{plan.slug}",
        match_field="plan",
        match_value=plan.slug,
        name=plan.name,
        description=plan.description,
        recurring_interval="month",
        trial_interval="day" if plan.trial_days else None,
        trial_interval_count=plan.trial_days,
        metadata=plan.to_polar_metadata(),
        price={
            "amount_type": "fixed",
            "price_amount": plan.price_usd_cents,
            "price_currency": "usd",
        },
        fallback_name_match=True,
    )


def build_desired_products(*, extra_user_price_cents: int | None) -> list[DesiredProduct]:
    desired = [_plan_to_desired(plan) for plan in PLAN_CATALOG]
    desired.append(
        DesiredProduct(
            key="addon:ai_credits",
            match_field="kind",
            match_value="ai_credits",
            name=str(AI_CREDITS_PRODUCT["name"]),
            description=str(AI_CREDITS_PRODUCT["description"]),
            recurring_interval=None,
            trial_interval=None,
            trial_interval_count=None,
            metadata=dict(AI_CREDITS_PRODUCT["metadata"]),
            price={
                "amount_type": "custom",
                "price_currency": str(AI_CREDITS_PRODUCT["currency"]),
                "minimum_amount": int(AI_CREDITS_PRODUCT["minimum_amount_cents"]),
                "preset_amount": int(AI_CREDITS_PRODUCT["preset_amount_cents"]),
            },
        )
    )
    if extra_user_price_cents is not None:
        desired.append(
            DesiredProduct(
                key="addon:extra_user",
                match_field="kind",
                match_value="extra_user",
                name=str(EXTRA_USER_PRODUCT["name"]),
                description=str(EXTRA_USER_PRODUCT["description"]),
                recurring_interval="month",
                trial_interval=None,
                trial_interval_count=None,
                metadata=dict(EXTRA_USER_PRODUCT["metadata"]),
                price={
                    "amount_type": "unit_based",
                    "unit_amount": extra_user_price_cents,
                    "price_currency": str(EXTRA_USER_PRODUCT["currency"]),
                },
            )
        )
    return desired


def _create_payload(spec: DesiredProduct) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": spec.name,
        "description": spec.description,
        "metadata": dict(spec.metadata),
        "prices": [dict(spec.price)],
    }
    if spec.recurring_interval is not None:
        payload["recurring_interval"] = spec.recurring_interval
        payload["recurring_interval_count"] = 1
    if spec.trial_interval is not None and spec.trial_interval_count:
        payload["trial_interval"] = spec.trial_interval
        payload["trial_interval_count"] = spec.trial_interval_count
    return payload


def _normalize_meta_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip().lower()


def _metadata_matches(existing: Any, desired: dict[str, str | int | bool]) -> bool:
    if not isinstance(existing, dict):
        return False
    for key, expected in desired.items():
        if key not in existing:
            return False
        if _normalize_meta_value(existing[key]) != _normalize_meta_value(expected):
            return False
    return True


def _active_prices(product: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        p
        for p in (product.get("prices") or [])
        if isinstance(p, dict) and not p.get("is_archived")
    ]


def _price_matches(existing_price: dict[str, Any], desired_price: dict[str, Any]) -> bool:
    if existing_price.get("amount_type") != desired_price.get("amount_type"):
        return False
    if str(existing_price.get("price_currency") or "").lower() != str(
        desired_price.get("price_currency") or ""
    ).lower():
        return False
    amount_type = desired_price["amount_type"]
    if amount_type == "fixed":
        return existing_price.get("price_amount") == desired_price.get("price_amount")
    if amount_type == "custom":
        return (
            existing_price.get("minimum_amount") == desired_price.get("minimum_amount")
            and existing_price.get("preset_amount") == desired_price.get("preset_amount")
        )
    if amount_type == "unit_based":
        return existing_price.get("unit_amount") == desired_price.get("unit_amount")
    return False


def _find_matching_product(
    existing_products: list[dict[str, Any]], spec: DesiredProduct
) -> dict[str, Any] | None:
    for product in existing_products:
        meta = product.get("metadata")
        if (
            isinstance(meta, dict)
            and _normalize_meta_value(meta.get(spec.match_field, "")) == spec.match_value.lower()
        ):
            return product
    if spec.fallback_name_match:
        for product in existing_products:
            if (
                str(product.get("name") or "").strip().lower() == spec.name.lower()
                and product.get("recurring_interval") == spec.recurring_interval
            ):
                return product
    return None


def _build_update_payload(
    existing: dict[str, Any], spec: DesiredProduct
) -> tuple[dict[str, Any] | None, list[str]]:
    changes: list[str] = []
    merged_metadata = dict(existing.get("metadata") or {}) if isinstance(existing.get("metadata"), dict) else {}
    merged_metadata.update(spec.metadata)

    if str(existing.get("name") or "") != spec.name:
        changes.append("name")
    if str(existing.get("description") or "") != spec.description:
        changes.append("description")
    if not _metadata_matches(existing.get("metadata"), spec.metadata):
        changes.append("metadata")
    if spec.recurring_interval is not None:
        if (existing.get("trial_interval") or None) != spec.trial_interval or (
            existing.get("trial_interval_count") or None
        ) != spec.trial_interval_count:
            changes.append("trial")

    active_prices = _active_prices(existing)
    matching_price = next((p for p in active_prices if _price_matches(p, spec.price)), None)
    if matching_price is None:
        changes.append("prices")

    if not changes:
        return None, []

    payload: dict[str, Any] = {
        "name": spec.name,
        "description": spec.description,
        "metadata": merged_metadata,
    }
    if spec.recurring_interval is not None:
        payload["trial_interval"] = spec.trial_interval
        payload["trial_interval_count"] = spec.trial_interval_count

    if matching_price is not None and matching_price.get("id"):
        # Conservar los precios activos actuales por ID para no archivarlos.
        payload["prices"] = [{"id": str(p["id"])} for p in active_prices if p.get("id")]
    else:
        payload["prices"] = [dict(spec.price)]
    return payload, changes


def _list_all_products(client: httpx.Client) -> list[dict[str, Any]]:
    products: list[dict[str, Any]] = []
    page = 1
    while True:
        resp = client.get(
            "/products/",
            params={"is_archived": "false", "limit": 100, "page": page},
        )
        resp.raise_for_status()
        body = resp.json()
        items = [p for p in (body.get("items") or []) if isinstance(p, dict)]
        products.extend(items)
        pagination = body.get("pagination") if isinstance(body, dict) else None
        max_page = int(pagination.get("max_page", 1)) if isinstance(pagination, dict) else 1
        if page >= max_page or not items:
            break
        page += 1
    return products


def _extract_price_ids(product: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(p["id"]) for p in _active_prices(product) if p.get("id"))


def sync_products(
    *,
    server: str,
    token: str | None,
    dry_run: bool,
    extra_user_price_cents: int | None,
    client: httpx.Client | None = None,
) -> list[SyncResult]:
    if server not in POLAR_API_BASES:
        raise ValueError(f"Entorno inválido: {server!r}. Usá 'production' o 'sandbox'.")

    desired = build_desired_products(extra_user_price_cents=extra_user_price_cents)
    results: list[SyncResult] = []

    if not token and not dry_run:
        raise RuntimeError(
            "Falta POLAR_ACCESS_TOKEN en el entorno (o usá --dry-run para simular sin token)."
        )

    existing_products: list[dict[str, Any]] = []
    owned_client: httpx.Client | None = None
    active_client = client
    if active_client is None and token:
        owned_client = httpx.Client(
            base_url=POLAR_API_BASES[server],
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )
        active_client = owned_client

    try:
        if active_client is not None:
            existing_products = _list_all_products(active_client)

        for spec in desired:
            existing = _find_matching_product(existing_products, spec)
            if existing is None:
                payload = _create_payload(spec)
                if dry_run or active_client is None:
                    results.append(
                        SyncResult(
                            key=spec.key,
                            name=spec.name,
                            action="CREATE",
                            product_id=None,
                            price_ids=(),
                            reason="No existe en Polar" if token else "Simulación sin conexión",
                            payload=payload,
                        )
                    )
                else:
                    resp = active_client.post("/products/", json=payload)
                    resp.raise_for_status()
                    created = resp.json()
                    results.append(
                        SyncResult(
                            key=spec.key,
                            name=spec.name,
                            action="CREATE",
                            product_id=str(created.get("id") or ""),
                            price_ids=_extract_price_ids(created),
                            reason="Creado",
                        )
                    )
                continue

            product_id = str(existing.get("id") or "")
            patch_payload, changes = _build_update_payload(existing, spec)
            if patch_payload is None:
                results.append(
                    SyncResult(
                        key=spec.key,
                        name=spec.name,
                        action="UNCHANGED",
                        product_id=product_id,
                        price_ids=_extract_price_ids(existing),
                        reason="Sin cambios",
                    )
                )
                continue

            if dry_run or active_client is None:
                results.append(
                    SyncResult(
                        key=spec.key,
                        name=spec.name,
                        action="UPDATE",
                        product_id=product_id,
                        price_ids=_extract_price_ids(existing),
                        reason=f"Cambios en: {', '.join(changes)}",
                        payload=patch_payload,
                    )
                )
            else:
                resp = active_client.patch(f"/products/{product_id}", json=patch_payload)
                resp.raise_for_status()
                updated = resp.json()
                results.append(
                    SyncResult(
                        key=spec.key,
                        name=spec.name,
                        action="UPDATE",
                        product_id=str(updated.get("id") or product_id),
                        price_ids=_extract_price_ids(updated),
                        reason=f"Actualizado ({', '.join(changes)})",
                    )
                )
    finally:
        if owned_client is not None:
            owned_client.close()

    if extra_user_price_cents is None:
        results.append(
            SyncResult(
                key="addon:extra_user",
                name=str(EXTRA_USER_PRODUCT["name"]),
                action="SKIPPED",
                product_id=None,
                price_ids=(),
                reason=(
                    "Precio de usuario extra aún no definido. Volvé a correr con "
                    "--extra-user-price-usd <monto> cuando lo definas."
                ),
            )
        )

    return results


def _format_text_report(
    results: list[SyncResult], *, server: str, dry_run: bool, has_token: bool
) -> str:
    lines: list[str] = [
        f"Polar sync — entorno: {server} ({POLAR_API_BASES[server]})",
        f"Modo: {'DRY-RUN (no se modificó nada)' if dry_run else 'APLICADO'}",
    ]
    if dry_run and not has_token:
        lines.append("Nota: sin POLAR_ACCESS_TOKEN, mostrando los payloads completos a crear.")
    lines.append("")
    for item in results:
        pid = item.product_id or "-"
        prices = ", ".join(item.price_ids) if item.price_ids else "-"
        lines.append(
            f"[{item.action:9}] {item.name:16} ({item.key}) | product_id={pid} | price_ids={prices}"
        )
        if item.reason:
            lines.append(f"            Motivo: {item.reason}")
        if dry_run and item.payload is not None:
            lines.append("            Payload:")
            for line in json.dumps(item.payload, indent=2, ensure_ascii=False).splitlines():
                lines.append(f"              {line}")
    lines.extend(
        [
            "",
            "Configuración en AloStudio (Ajustes → Instalación → Cobros (Polar)):",
            f"  POLAR_SERVER={server}",
            "  POLAR_ACCESS_TOKEN=<tu token de organización de Polar>",
            "  POLAR_WEBHOOK_SECRET=<el whsec_... del webhook de Polar>",
            "  (AloStudio lee los planes y sus metadatos automáticamente desde Polar.)",
        ]
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Crea o actualiza de forma idempotente los productos de AloStudio en Polar."
    )
    parser.add_argument(
        "--server",
        choices=("production", "sandbox"),
        default="production",
        help="Entorno de Polar destino (por defecto: production).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra lo que haría sin crear ni actualizar nada en Polar.",
    )
    parser.add_argument(
        "--extra-user-price-usd",
        default=None,
        help="Precio mensual por usuario extra en USD (ej. 4 o 4.50). Si se omite, se salta ese producto.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Imprime el resultado en formato JSON.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    extra_cents = resolve_extra_user_price_cents()
    if args.extra_user_price_usd is not None:
        try:
            extra_cents = parse_usd_to_cents(args.extra_user_price_usd)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    token = os.getenv("POLAR_ACCESS_TOKEN", "").strip() or None
    try:
        results = sync_products(
            server=args.server,
            token=token,
            dry_run=args.dry_run,
            extra_user_price_cents=extra_cents,
        )
    except (RuntimeError, ValueError, httpx.HTTPError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(
            json.dumps(
                {
                    "server": args.server,
                    "api_base": POLAR_API_BASES[args.server],
                    "dry_run": args.dry_run,
                    "results": [
                        {
                            "key": r.key,
                            "name": r.name,
                            "action": r.action,
                            "product_id": r.product_id,
                            "price_ids": list(r.price_ids),
                            "reason": r.reason,
                            **({"payload": r.payload} if args.dry_run and r.payload else {}),
                        }
                        for r in results
                    ],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(
            _format_text_report(
                results, server=args.server, dry_run=args.dry_run, has_token=bool(token)
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
