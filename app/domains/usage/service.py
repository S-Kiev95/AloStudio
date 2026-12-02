"""The month's spend for one account (F6): what Meta charged for WhatsApp,
how it splits by number, category, pricing type, country, template and
campaign, the AI calls (by purpose, provider/model and day), and the previous
month's totals for comparison."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.campaigns.models import Campaign
from app.domains.conversations.models import Message
from app.domains.decisions.models import DecisionSettings
from app.domains.inboxes.models import Inbox, WhatsappChannel
from app.domains.usage.ai import PRICES_CHECKED_ON, ai_provider
from app.domains.usage.models import KIND_AI, KIND_WHATSAPP, UsageRecord, WhatsappCostDay

TEMPLATE_CATEGORIES = frozenset(
    {
        "MARKETING",
        "MARKETING_LITE",
        "UTILITY",
        "AUTHENTICATION",
        "AUTHENTICATION_INTERNATIONAL",
    }
)


def month_bounds(month: str | None) -> tuple[date, date, datetime, datetime]:
    """``YYYY-MM`` → first and last day, and the UTC datetimes around them.
    Defaults to the current month; 422 on anything else."""
    today = datetime.now(UTC).date()
    if month:
        try:
            year, mon = (int(x) for x in month.split("-", 1))
            first = date(year, mon, 1)
        except (ValueError, TypeError) as exc:
            raise ChatwootHTTPException(
                status_code=422, detail={"message": "month va como AAAA-MM."}
            ) from exc
    else:
        first = today.replace(day=1)
    nxt = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    last = date.fromordinal(nxt.toordinal() - 1)
    return (
        first,
        last,
        datetime(first.year, first.month, 1, tzinfo=UTC),
        datetime(nxt.year, nxt.month, 1, tzinfo=UTC),
    )


def _money(value: Decimal | float | None) -> float:
    return round(float(value or 0), 4)


async def _whatsapp_meta(
    session: AsyncSession, account_id: int, first: date, last: date
) -> dict[str, Any]:
    rows = (
        await session.exec(
            select(WhatsappCostDay).where(
                WhatsappCostDay.account_id == account_id,
                WhatsappCostDay.day >= first,
                WhatsappCostDay.day <= last,
            )
        )
    ).all()
    inboxes = (
        await session.exec(select(Inbox).where(Inbox.account_id == account_id))
    ).all()
    inbox_names = {i.id: i.name for i in inboxes}
    wa_channel_ids = [
        i.channel_id
        for i in inboxes
        if i.channel_type == "Channel::Whatsapp" and i.channel_id is not None
    ]
    channel_phones: dict[int, str | None] = {}
    if wa_channel_ids:
        channels = (
            await session.exec(
                select(WhatsappChannel).where(
                    WhatsappChannel.id.in_(wa_channel_ids)  # type: ignore[union-attr]
                )
            )
        ).all()
        by_channel_id = {ch.id: ch.phone_number for ch in channels if ch.id is not None}
        for i in inboxes:
            if i.id is not None and i.channel_type == "Channel::Whatsapp":
                channel_phones[i.id] = by_channel_id.get(i.channel_id)  # type: ignore[arg-type]

    by_category: dict[str, list[Any]] = defaultdict(lambda: [0, Decimal(0)])
    cat_split: dict[str, list[Any]] = defaultdict(lambda: [0, 0, Decimal(0)])
    by_pricing_type: dict[str, list[Any]] = defaultdict(lambda: [0, Decimal(0)])
    by_inbox: dict[int, list[Any]] = defaultdict(lambda: [0, 0, Decimal(0)])
    by_country: dict[str, list[Any]] = defaultdict(lambda: [0, Decimal(0)])
    by_day: dict[date, Decimal] = defaultdict(Decimal)
    regular: dict[str, list[Any]] = defaultdict(lambda: [0, Decimal(0)])
    service_totals = [0, 0, Decimal(0)]  # [volume, billable_volume, cost]
    currencies: set[str] = set()
    total = Decimal(0)
    volume = 0
    billable = 0
    synced: datetime | None = None
    for r in rows:
        cat_upper = (r.pricing_category or "UNKNOWN").upper()
        ptype_upper = (r.pricing_type or "UNKNOWN").upper()
        is_reg = ptype_upper == "REGULAR"

        by_category[r.pricing_category][0] += r.volume
        by_category[r.pricing_category][1] += r.cost
        by_pricing_type[ptype_upper][0] += r.volume
        by_pricing_type[ptype_upper][1] += r.cost
        by_country[r.country][0] += r.volume
        by_country[r.country][1] += r.cost

        by_inbox[r.inbox_id][0] += r.volume
        if is_reg:
            by_inbox[r.inbox_id][1] += r.volume
        by_inbox[r.inbox_id][2] += r.cost

        cat_split[cat_upper][0] += r.volume
        if is_reg:
            cat_split[cat_upper][1] += r.volume
        cat_split[cat_upper][2] += r.cost

        if cat_upper not in TEMPLATE_CATEGORIES:
            service_totals[0] += r.volume
            if is_reg:
                service_totals[1] += r.volume
            service_totals[2] += r.cost

        by_day[r.day] += r.cost
        total += r.cost
        volume += r.volume
        if is_reg:
            billable += r.volume
            regular[cat_upper][0] += r.volume
            regular[cat_upper][1] += r.cost
        if r.currency:
            currencies.add(r.currency)
        synced = max(synced, r.synced_at) if synced else r.synced_at

    def listing(bucket: dict[Any, list[Any]], name: str) -> list[dict[str, Any]]:
        return sorted(
            (
                {name: k, "volume": v[0], "cost": _money(v[1])}
                for k, v in bucket.items()
            ),
            key=lambda x: (-x["cost"], -x["volume"]),
        )

    template_categories = sorted(
        (
            {
                "category": k,
                "volume": v[0],
                "billable_volume": v[1],
                "free_volume": max(v[0] - v[1], 0),
                "cost": _money(v[2]),
            }
            for k, v in cat_split.items()
            if k in TEMPLATE_CATEGORIES
        ),
        key=lambda x: (-x["cost"], -x["volume"]),
    )
    inbox_rows = sorted(
        (
            {
                "inbox_id": k,
                "name": inbox_names.get(k),
                "phone_number": channel_phones.get(k),
                "volume": v[0],
                "billable_volume": v[1],
                "cost": _money(v[2]),
            }
            for k, v in by_inbox.items()
        ),
        key=lambda x: (-x["cost"], -x["volume"]),
    )

    return {
        "currency": next(iter(currencies)) if len(currencies) == 1 else None,
        "total_cost": _money(total),
        "messages": volume,
        "billable_messages": billable,
        "by_category": listing(by_category, "category"),
        "template_categories": template_categories,
        "service_messages": {
            "volume": service_totals[0],
            "billable_volume": service_totals[1],
            "free_volume": max(service_totals[0] - service_totals[1], 0),
            "cost": _money(service_totals[2]),
        },
        "by_pricing_type": listing(by_pricing_type, "pricing_type"),
        "by_country": listing(by_country, "country"),
        "by_inbox": inbox_rows,
        "by_day": [
            {"day": d.isoformat(), "cost": _money(c)} for d, c in sorted(by_day.items())
        ],
        "last_synced_at": int(synced.timestamp()) if synced else None,
        # Unit cost per category (billable only), to value per-campaign/template counts.
        "_unit_cost": {
            k: (v[1] / v[0]) for k, v in regular.items() if v[0]
        },
    }


def _accumulate_whatsapp_estimate(
    entry: dict[str, Any],
    *,
    category: str | None,
    is_billable: bool | None,
    count: int,
    reported: Decimal | None,
    unit_cost: dict[str, Decimal],
) -> None:
    entry["messages"] += count
    if is_billable:
        entry["billable_messages"] += count
        if reported is not None:
            entry["estimated_cost"] += Decimal(reported)
        else:
            unit = unit_cost.get(str(category or "").upper())
            if unit is None:
                entry["exact"] = False
            else:
                entry["estimated_cost"] += unit * count


async def _campaigns(
    session: AsyncSession,
    account_id: int,
    start: datetime,
    end: datetime,
    unit_cost: dict[str, Decimal],
) -> list[dict[str, Any]]:
    rows = (
        await session.exec(
            select(
                UsageRecord.campaign_id,
                UsageRecord.category,
                UsageRecord.billable,
                func.count(),
                func.sum(UsageRecord.cost),
            )
            .where(
                UsageRecord.account_id == account_id,
                UsageRecord.kind == KIND_WHATSAPP,
                UsageRecord.campaign_id.is_not(None),  # type: ignore[union-attr]
                UsageRecord.occurred_at >= start,
                UsageRecord.occurred_at < end,
            )
            .group_by(UsageRecord.campaign_id, UsageRecord.category, UsageRecord.billable)
        )
    ).all()
    if not rows:
        return []
    per: dict[int, dict[str, Any]] = {}
    for campaign_id, category, is_billable, count, reported in rows:
        entry = per.setdefault(
            campaign_id,
            {"messages": 0, "billable_messages": 0, "estimated_cost": Decimal(0), "exact": True},
        )
        _accumulate_whatsapp_estimate(
            entry,
            category=category,
            is_billable=is_billable,
            count=int(count),
            reported=reported,
            unit_cost=unit_cost,
        )
    campaigns = {
        c.id: c
        for c in (
            await session.exec(
                select(Campaign).where(
                    Campaign.account_id == account_id,
                    Campaign.id.in_(list(per)),  # type: ignore[union-attr]
                )
            )
        ).all()
    }
    out = []
    for campaign_id, entry in per.items():
        c = campaigns.get(campaign_id)
        out.append(
            {
                "campaign_id": c.display_id if c else None,
                "title": c.title if c else None,
                "inbox_id": c.inbox_id if c else None,
                "messages": entry["messages"],
                "billable_messages": entry["billable_messages"],
                "estimated_cost": _money(entry["estimated_cost"]),
                "complete": entry["exact"],
            }
        )
    return sorted(out, key=lambda x: -x["estimated_cost"])


async def _templates(
    session: AsyncSession,
    account_id: int,
    start: datetime,
    end: datetime,
    unit_cost: dict[str, Decimal],
) -> list[dict[str, Any]]:
    tpl_expr = func.coalesce(
        UsageRecord.template_name,
        Message.additional_attributes["template_params"]["name"].astext,  # type: ignore[index]
    )
    rows = (
        await session.exec(
            select(
                tpl_expr,
                UsageRecord.category,
                UsageRecord.billable,
                func.count(),
                func.sum(UsageRecord.cost),
            )
            .outerjoin(
                Message,
                (Message.account_id == UsageRecord.account_id)
                & (Message.source_id == UsageRecord.source_id),
            )
            .where(
                UsageRecord.account_id == account_id,
                UsageRecord.kind == KIND_WHATSAPP,
                UsageRecord.occurred_at >= start,
                UsageRecord.occurred_at < end,
                tpl_expr.is_not(None),
                tpl_expr != "",
            )
            .group_by(tpl_expr, UsageRecord.category, UsageRecord.billable)
        )
    ).all()
    if not rows:
        return []
    per: dict[str, dict[str, Any]] = {}
    for tpl_name, category, is_billable, count, reported in rows:
        name = str(tpl_name).strip()
        if not name:
            continue
        entry = per.setdefault(
            name,
            {
                "category": str(category or "").upper() or None,
                "messages": 0,
                "billable_messages": 0,
                "estimated_cost": Decimal(0),
                "exact": True,
            },
        )
        if not entry["category"] and category:
            entry["category"] = str(category).upper()
        _accumulate_whatsapp_estimate(
            entry,
            category=category,
            is_billable=is_billable,
            count=int(count),
            reported=reported,
            unit_cost=unit_cost,
        )
    return sorted(
        (
            {
                "template_name": name,
                "category": entry["category"],
                "messages": entry["messages"],
                "billable_messages": entry["billable_messages"],
                "estimated_cost": _money(entry["estimated_cost"]),
                "complete": entry["exact"],
            }
            for name, entry in per.items()
        ),
        key=lambda x: (-x["estimated_cost"], -x["messages"]),
    )


async def _ai(
    session: AsyncSession,
    account_id: int,
    start: datetime,
    end: datetime,
    *,
    include_breakdown: bool = True,
) -> dict[str, Any]:
    rows = (
        await session.exec(
            select(
                UsageRecord.category,
                UsageRecord.pricing_type,
                UsageRecord.model,
                func.count(),
                func.sum(UsageRecord.input_tokens),
                func.sum(UsageRecord.output_tokens),
                func.sum(UsageRecord.audio_seconds),
                func.sum(UsageRecord.cost),
            )
            .where(
                UsageRecord.account_id == account_id,
                UsageRecord.kind == KIND_AI,
                UsageRecord.occurred_at >= start,
                UsageRecord.occurred_at < end,
            )
            .group_by(UsageRecord.category, UsageRecord.pricing_type, UsageRecord.model)
        )
    ).all()

    total_cost = Decimal(0)
    total_requests = 0
    total_in = 0
    total_out = 0
    total_audio = 0

    item_buckets: dict[tuple[str | None, str | None], dict[str, Any]] = {}
    purpose_buckets: dict[str, dict[str, Any]] = {}
    provider_buckets: dict[str, dict[str, Any]] = {}

    for purpose, ptype, model, count, tin, tout, taudio, cost in rows:
        req = int(count or 0)
        in_tok = int(tin or 0)
        out_tok = int(tout or 0)
        aud_s = int(taudio or 0)
        dec_cost = Decimal(str(cost or 0))
        prov = ai_provider(model, ptype)

        total_cost += dec_cost
        total_requests += req
        total_in += in_tok
        total_out += out_tok
        total_audio += aud_s

        if not include_breakdown:
            continue

        ik = (purpose, model)
        ib = item_buckets.setdefault(
            ik,
            {
                "purpose": purpose,
                "model": model,
                "provider": prov,
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "audio_seconds": 0,
                "_cost": Decimal(0),
            },
        )
        ib["requests"] += req
        ib["input_tokens"] += in_tok
        ib["output_tokens"] += out_tok
        ib["audio_seconds"] += aud_s
        ib["_cost"] += dec_cost

        pkey = purpose or "other"
        pb = purpose_buckets.setdefault(
            pkey,
            {
                "purpose": pkey,
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "audio_seconds": 0,
                "_cost": Decimal(0),
            },
        )
        pb["requests"] += req
        pb["input_tokens"] += in_tok
        pb["output_tokens"] += out_tok
        pb["audio_seconds"] += aud_s
        pb["_cost"] += dec_cost

        prb = provider_buckets.setdefault(
            prov,
            {
                "provider": prov,
                "models": set(),
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "audio_seconds": 0,
                "_cost": Decimal(0),
            },
        )
        if model:
            prb["models"].add(model)
        prb["requests"] += req
        prb["input_tokens"] += in_tok
        prb["output_tokens"] += out_tok
        prb["audio_seconds"] += aud_s
        prb["_cost"] += dec_cost

    if not include_breakdown:
        return {
            "currency": "USD",
            "total_cost": _money(total_cost),
            "requests": total_requests,
            "input_tokens": total_in,
            "output_tokens": total_out,
            "audio_seconds": total_audio,
        }

    # Always surface F10 classification when enabled on the account, even at $0 / 0 calls.
    decisions_row = await session.get(DecisionSettings, account_id)
    if decisions_row is not None and decisions_row.enabled and "decisions" not in purpose_buckets:
        purpose_buckets["decisions"] = {
            "purpose": "decisions",
            "requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "audio_seconds": 0,
            "_cost": Decimal(0),
        }

    day_expr = func.date(func.timezone("UTC", UsageRecord.occurred_at))
    day_rows = (
        await session.exec(
            select(day_expr, func.count(), func.sum(UsageRecord.cost))
            .where(
                UsageRecord.account_id == account_id,
                UsageRecord.kind == KIND_AI,
                UsageRecord.occurred_at >= start,
                UsageRecord.occurred_at < end,
            )
            .group_by(day_expr)
            .order_by(day_expr)
        )
    ).all()
    by_day = [
        {"day": d.isoformat(), "requests": int(cnt or 0), "cost": _money(c)}
        for d, cnt, c in day_rows
        if d is not None
    ]

    items = sorted(
        (
            {
                "purpose": b["purpose"],
                "model": b["model"],
                "provider": b["provider"],
                "requests": b["requests"],
                "input_tokens": b["input_tokens"],
                "output_tokens": b["output_tokens"],
                "audio_seconds": b["audio_seconds"],
                "cost": _money(b["_cost"]),
            }
            for b in item_buckets.values()
        ),
        key=lambda x: (-x["cost"], -x["requests"]),
    )
    by_purpose = sorted(
        (
            {
                "purpose": b["purpose"],
                "requests": b["requests"],
                "input_tokens": b["input_tokens"],
                "output_tokens": b["output_tokens"],
                "audio_seconds": b["audio_seconds"],
                "cost": _money(b["_cost"]),
            }
            for b in purpose_buckets.values()
        ),
        key=lambda x: (-x["cost"], -x["requests"]),
    )
    by_provider = sorted(
        (
            {
                "provider": b["provider"],
                "models": sorted(b["models"]),
                "requests": b["requests"],
                "input_tokens": b["input_tokens"],
                "output_tokens": b["output_tokens"],
                "audio_seconds": b["audio_seconds"],
                "cost": _money(b["_cost"]),
            }
            for b in provider_buckets.values()
        ),
        key=lambda x: (-x["cost"], -x["requests"]),
    )

    return {
        "currency": "USD",
        "total_cost": _money(total_cost),
        "requests": total_requests,
        "input_tokens": total_in,
        "output_tokens": total_out,
        "audio_seconds": total_audio,
        "by_day": by_day,
        "by_purpose": by_purpose,
        "by_provider": by_provider,
        "items": items,
        "prices_checked_on": PRICES_CHECKED_ON,
    }


async def _previous_summary(
    session: AsyncSession, account_id: int, first: date
) -> dict[str, Any]:
    prev_last_hint = first - timedelta(days=1)
    prev_month = prev_last_hint.strftime("%Y-%m")
    p_first, p_last, p_start, p_end = month_bounds(prev_month)
    wa = await _whatsapp_meta(session, account_id, p_first, p_last)
    unit_cost = wa.pop("_unit_cost")
    prev_campaigns = await _campaigns(session, account_id, p_start, p_end, unit_cost)
    prev_ai = await _ai(session, account_id, p_start, p_end, include_breakdown=False)
    return {
        "month": prev_month,
        "whatsapp": {
            "currency": wa["currency"],
            "total_cost": wa["total_cost"],
            "messages": wa["messages"],
            "billable_messages": wa["billable_messages"],
        },
        "campaigns": {
            "count": len(prev_campaigns),
            "estimated_cost": _money(
                sum((Decimal(str(c["estimated_cost"])) for c in prev_campaigns), Decimal(0))
            ),
        },
        "ai": prev_ai,
    }


async def month_summary(
    session: AsyncSession, *, account_id: int, month: str | None
) -> dict[str, Any]:
    first, last, start, end = month_bounds(month)
    whatsapp = await _whatsapp_meta(session, account_id, first, last)
    unit_cost = whatsapp.pop("_unit_cost")
    whatsapp["by_template"] = await _templates(session, account_id, start, end, unit_cost)
    return {
        "month": first.strftime("%Y-%m"),
        "whatsapp": whatsapp,
        "campaigns": await _campaigns(session, account_id, start, end, unit_cost),
        "ai": await _ai(session, account_id, start, end),
        "previous_month": await _previous_summary(session, account_id, first),
    }


__all__ = ["month_bounds", "month_summary"]
