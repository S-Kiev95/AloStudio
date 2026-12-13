"""Statistics of a poll or a form (F20): who got it, who answered, when, and
what they answered.

Each domain finds its sends (every message that carried the poll or form:
from a chat, a campaign or Instagram) and its answers; :func:`overview`
turns them into what the panel and the agent show:

  * the funnel per contact for the sends of the period: reached (a send that
    didn't fail), delivered, read and answered (an answer that belongs to
    one of those sends), with the response rate;
  * how long people take to answer, and on which day and hour they answer;
  * the sends and answers of each day and of each source;
  * each question's answers (:func:`options_summary`, :func:`numbers_summary`,
    :func:`dates_summary`, :func:`texts_summary`).

An answer belongs to the last send its contact got before it (that send's
source); one with no send before it belongs to ``other``. A contact who
answered got and read the message, even when WhatsApp never said so (people
can turn read receipts off). :func:`breakdown_rows` flattens it all into the
table the panel shows and exports.
"""

from __future__ import annotations

import math
import re
import unicodedata
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from statistics import fmean, median
from typing import Any

from sqlalchemy import literal
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.i18n import t
from app.domains.campaigns.models import Campaign
from app.domains.conversations.models import (
    MESSAGE_STATUS_DELIVERED,
    MESSAGE_STATUS_FAILED,
    MESSAGE_STATUS_READ,
    MESSAGE_TYPE_OUTGOING,
    MESSAGE_TYPE_TEMPLATE,
    Conversation,
    Message,
)

SOURCE_CHAT = "chat"
SOURCE_INSTAGRAM = "instagram"
SOURCE_OTHER = "other"
CAMPAIGN_SOURCE = "campaign:"
# A period without dates draws the days from the first to the last one with
# data, up to about a year back from the last.
MAX_DAYS = 400
NUMBER_BUCKETS = 6
TOP_TEXTS = 10
RECENT_TEXTS = 15
TOP_DOMAINS = 5
# A number answer past this is a typo (or a phone number in the wrong box).
MAX_NUMBER = 1e12
# Dates outside these bounds can't hold data: an open end, or an empty period.
EARLIEST = datetime(2000, 1, 1, tzinfo=UTC)
LATEST = datetime(2100, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Send:
    """A message that carried the poll or form."""

    contact_id: int
    at: datetime
    status: int
    source: str


@dataclass(frozen=True, slots=True)
class Answer:
    """A poll's answer or a form's submission: its values by question key."""

    contact_id: int
    at: datetime
    values: dict[str, Any]


@dataclass(frozen=True, slots=True)
class Filters:
    since: datetime | None = None
    until: datetime | None = None
    # A source key (``chat``, ``instagram``, ``campaign:12``, ``other``);
    # None is every source.
    source: str | None = None
    # The viewer's zone, in minutes east of UTC: days and hours are theirs.
    offset_minutes: int = 0

    def covers(self, at: datetime) -> bool:
        at = _aware(at)
        return (self.since is None or at >= self.since) and (self.until is None or at <= self.until)

    def takes(self, source: str) -> bool:
        return self.source is None or self.source == source


def campaign_source(campaign_id: int) -> str:
    return f"{CAMPAIGN_SOURCE}{campaign_id}"


def _aware(at: datetime) -> datetime:
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def _bounded(at: datetime | None) -> datetime | None:
    return None if at is None else min(max(at, EARLIEST), LATEST)


def _hours_offset(hours: float | None) -> int:
    """Hours east of UTC as minutes, within the zones that exist."""
    if hours is None or not math.isfinite(hours):
        return 0
    return max(-14 * 60, min(14 * 60, round(hours * 60)))


def _unix(raw: str | None) -> datetime | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return _bounded(datetime.fromtimestamp(int(str(raw).strip()), tz=UTC))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def filters_from_query(
    since: str | None,
    until: str | None,
    source: str | None,
    timezone_offset: str | None,
) -> Filters:
    """The panel's query, like the reports': ``since`` and ``until`` in Unix
    seconds, ``timezone_offset`` in hours east of UTC; ``source`` is a key,
    or ``all``."""
    try:
        hours = float(timezone_offset) if timezone_offset else None
    except (TypeError, ValueError):
        hours = None
    picked = (source or "").strip()
    return Filters(
        since=_unix(since),
        until=_unix(until),
        source=picked if picked and picked != "all" else None,
        offset_minutes=_hours_offset(hours),
    )


def _iso(raw: str | None, name: str, offset_minutes: int) -> datetime | None:
    """An ISO 8601 date or datetime; without an offset, in the asker's zone."""
    if raw is None or str(raw).strip() == "":
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO 8601 date or datetime") from exc
    if parsed.year < EARLIEST.year:
        return EARLIEST
    if parsed.year >= LATEST.year:
        return LATEST
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone(timedelta(minutes=offset_minutes)))
    return parsed.astimezone(UTC)


def filters_for_agent(
    since: str | None,
    until: str | None,
    source: str | None,
    utc_offset_hours: float | None,
) -> Filters:
    """The MCP tools' arguments: ISO 8601 dates, and the zone of the person
    asking in hours east of UTC (days and hours are counted in it)."""
    offset = _hours_offset(utc_offset_hours)
    picked = (source or "").strip()
    return Filters(
        since=_iso(since, "since", offset),
        until=_iso(until, "until", offset),
        source=picked if picked and picked != "all" else None,
        offset_minutes=offset,
    )


def _pct(part: float, whole: float) -> float | None:
    return round(part * 100 / whole, 1) if whole else None


def _filled(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    if isinstance(value, list):
        return len(value) > 0
    return True


# ---------------------------------------------------------------------------
# Sends and answers
# ---------------------------------------------------------------------------
async def sends_of(
    session: AsyncSession,
    *,
    account_id: int,
    since: datetime,
    match: Any,
    instagram: Any = None,
) -> list[Send]:
    """The account's outgoing messages from ``since`` (when the poll or form
    was made: none went out before) that ``match`` picks, as sends. One with
    a campaign is that campaign's; one that ``instagram`` picks went out on
    Instagram; the rest, from a chat."""
    on_instagram = instagram if instagram is not None else literal(False)
    rows = (
        await session.exec(
            select(  # type: ignore[call-overload]
                Message.status,
                Message.created_at,
                Conversation.contact_id,
                Message.additional_attributes["campaign_id"].astext,
                on_instagram,
            )
            .join(Conversation, col(Conversation.id) == col(Message.conversation_id))
            .where(
                Message.account_id == account_id,
                # A margin for clocks that don't agree.
                col(Message.created_at) >= _aware(since) - timedelta(hours=1),
                col(Message.message_type).in_((MESSAGE_TYPE_OUTGOING, MESSAGE_TYPE_TEMPLATE)),
                match,
            )
        )
    ).all()
    out = []
    for status, at, contact_id, campaign_id, by_instagram in rows:
        if campaign_id and str(campaign_id).isdigit():
            source = campaign_source(int(campaign_id))
        elif by_instagram:
            source = SOURCE_INSTAGRAM
        else:
            source = SOURCE_CHAT
        out.append(Send(contact_id=contact_id, at=at, status=int(status or 0), source=source))
    return out


async def campaign_labels(
    session: AsyncSession, account_id: int, sends: list[Send]
) -> dict[str, str]:
    """The title of each campaign the sends came from, by source key."""
    ids = {
        int(s.source[len(CAMPAIGN_SOURCE) :]) for s in sends if s.source.startswith(CAMPAIGN_SOURCE)
    }
    if not ids:
        return {}
    rows = (
        await session.exec(
            select(Campaign.id, Campaign.title).where(
                Campaign.account_id == account_id, col(Campaign.id).in_(ids)
            )
        )
    ).all()
    return {campaign_source(int(cid)): title for cid, title in rows if cid is not None}


def _attribute(answers: list[Answer], sends: list[Send]) -> list[tuple[Answer, Send | None]]:
    """Each answer with the last send (that didn't fail) its contact got
    before it."""
    by_contact: dict[int, list[Send]] = defaultdict(list)
    for send in sends:
        if send.status != MESSAGE_STATUS_FAILED:
            by_contact[send.contact_id].append(send)
    times: dict[int, list[datetime]] = {}
    for contact_id, items in by_contact.items():
        items.sort(key=lambda s: _aware(s.at))
        times[contact_id] = [_aware(s.at) for s in items]
    out: list[tuple[Answer, Send | None]] = []
    for answer in answers:
        index = bisect_right(times.get(answer.contact_id, []), _aware(answer.at))
        out.append((answer, by_contact[answer.contact_id][index - 1] if index else None))
    return out


def _source_of(send: Send | None) -> str:
    return send.source if send is not None else SOURCE_OTHER


def _funnel(sends: list[Send], pairs: list[tuple[Answer, Send | None]]) -> dict[str, Any]:
    """Per contact, for these sends: reached (one didn't fail), delivered,
    read, and answered: an answer (at any time later, inside the period or
    not) that belongs to one of these sends. So a reminder from the chat
    gets the answers that came after it, not the campaign before it."""
    cohort: set[Send] = set()
    delivered: set[int] = set()
    read: set[int] = set()
    failed = 0
    for send in sends:
        if send.status == MESSAGE_STATUS_FAILED:
            failed += 1
            continue
        cohort.add(send)
        if send.status in (MESSAGE_STATUS_DELIVERED, MESSAGE_STATUS_READ):
            delivered.add(send.contact_id)
        if send.status == MESSAGE_STATUS_READ:
            read.add(send.contact_id)
    answered = {a.contact_id for a, s in pairs if s is not None and s in cohort}
    delivered |= answered
    read |= answered
    reached = len({s.contact_id for s in cohort})
    return {
        "messages": len(sends),
        "failed": failed,
        "reached": reached,
        "delivered": len(delivered),
        "read": len(read),
        "answered": len(answered),
        "pending": reached - len(answered),
        "delivery_rate": _pct(len(delivered), reached),
        "read_rate": _pct(len(read), reached),
        "response_rate": _pct(len(answered), reached),
    }


def _timing(pairs: list[tuple[Answer, Send | None]]) -> dict[str, Any]:
    """How long after their send people answered."""
    minutes = sorted(
        max(0.0, (_aware(a.at) - _aware(s.at)).total_seconds() / 60)
        for a, s in pairs
        if s is not None
    )
    within_hour = sum(1 for m in minutes if m <= 60)
    within_day = sum(1 for m in minutes if m <= 24 * 60)
    return {
        "measured": len(minutes),
        "median_minutes": round(median(minutes), 1) if minutes else None,
        "within_hour": within_hour,
        "within_day": within_day,
        "later": len(minutes) - within_day,
    }


def _local(at: datetime, offset_minutes: int) -> datetime:
    return (_aware(at).astimezone(UTC) + timedelta(minutes=offset_minutes)).replace(tzinfo=None)


def _by_day(sends: list[Send], answers: list[Answer], filters: Filters) -> list[dict[str, Any]]:
    offset = filters.offset_minutes
    sent = Counter(_local(s.at, offset).date() for s in sends)
    got = Counter(_local(a.at, offset).date() for a in answers)
    days = set(sent) | set(got)
    first = _local(filters.since, offset).date() if filters.since else min(days, default=None)
    last = _local(filters.until, offset).date() if filters.until else max(days, default=None)
    if last is not None:
        # Not past today (or the last day with data): no days to come.
        last = min(last, max([_local(datetime.now(UTC), offset).date(), *days]))
    if first is None or last is None or first > last:
        return []
    first = max(first, last - timedelta(days=MAX_DAYS - 1))
    out = []
    day = first
    while day <= last:
        out.append({"date": day.isoformat(), "sends": sent[day], "answers": got[day]})
        day += timedelta(days=1)
    return out


def _grid(answers: list[Answer], offset_minutes: int) -> list[list[int]]:
    """Answers per weekday (Monday first) and hour, in the viewer's zone."""
    grid = [[0] * 24 for _ in range(7)]
    for answer in answers:
        local = _local(answer.at, offset_minutes)
        grid[local.weekday()][local.hour] += 1
    return grid


def _sources(
    sends: list[Send],
    pairs: list[tuple[Answer, Send | None]],
    filters: Filters,
    labels: dict[str, str],
) -> list[dict[str, Any]]:
    """Every source the poll or form went out from (for the filter), with its
    funnel in the period."""
    order = [SOURCE_CHAT, SOURCE_INSTAGRAM]
    campaigns: list[str] = []
    for send in sorted(sends, key=lambda s: _aware(s.at), reverse=True):
        if send.source.startswith(CAMPAIGN_SOURCE) and send.source not in campaigns:
            campaigns.append(send.source)
    seen = {s.source for s in sends} | {_source_of(s) for _, s in pairs}
    keys = [k for k in [*order, *campaigns, SOURCE_OTHER] if k in seen]
    out = []
    for key in keys:
        funnel = _funnel([s for s in sends if s.source == key and filters.covers(s.at)], pairs)
        out.append(
            {
                "key": key,
                "label": labels.get(key),
                "messages": funnel["messages"],
                "reached": funnel["reached"],
                "read": funnel["read"],
                "answered": funnel["answered"],
                "response_rate": funnel["response_rate"],
                "answers": sum(
                    1 for a, s in pairs if _source_of(s) == key and filters.covers(a.at)
                ),
            }
        )
    return out


def _kept(
    pairs: list[tuple[Answer, Send | None]], filters: Filters
) -> list[tuple[Answer, Send | None]]:
    """The answers of the period, from the source picked."""
    return [(a, s) for a, s in pairs if filters.covers(a.at) and filters.takes(_source_of(s))]


def _newest_first(pairs: list[tuple[Answer, Send | None]]) -> list[Answer]:
    return sorted((a for a, _ in pairs), key=lambda a: _aware(a.at), reverse=True)


def answers_in(sends: list[Send], answers: list[Answer], filters: Filters) -> list[Answer]:
    """The answers of the period and source, newest first. Without a source
    picked the sends aren't needed."""
    return _newest_first(_kept(_attribute(answers, sends), filters))


def overview(
    *,
    sends: list[Send],
    answers: list[Answer],
    filters: Filters,
    labels: dict[str, str],
) -> tuple[dict[str, Any], list[Answer]]:
    """The numbers of the sends and answers in the period and source, and
    those answers (the ones the questions are counted on), newest first."""
    pairs = _attribute(answers, sends)
    in_sends = [s for s in sends if filters.covers(s.at) and filters.takes(s.source)]
    in_pairs = _kept(pairs, filters)
    in_answers = _newest_first(in_pairs)
    stats = {
        "filters": {
            "since": filters.since.isoformat() if filters.since else None,
            "until": filters.until.isoformat() if filters.until else None,
            "source": filters.source,
            "utc_offset_minutes": filters.offset_minutes,
        },
        "funnel": _funnel(in_sends, pairs),
        "answers": {
            "total": len(in_answers),
            "contacts": len({a.contact_id for a in in_answers}),
        },
        "timing": _timing(in_pairs),
        "by_day": _by_day(in_sends, in_answers, filters),
        "by_weekday_hour": _grid(in_answers, filters.offset_minutes),
        "sources": _sources(sends, pairs, filters, labels),
    }
    return stats, in_answers


# ---------------------------------------------------------------------------
# A question's answers
# ---------------------------------------------------------------------------
def options_summary(options: list[str], values: list[Any], *, multi: bool) -> dict[str, Any]:
    """How many chose each option, and their share of those who answered.
    With several options a person counts in each one they picked, so the
    shares add up to more than 100."""
    counts = dict.fromkeys(options, 0)
    answered = 0
    picked = 0
    for value in values:
        given = value if isinstance(value, list) else [value]
        picks = [p for p in dict.fromkeys(g for g in given if isinstance(g, str)) if p in counts]
        if not picks:
            continue
        answered += 1
        picked += len(picks)
        for pick in picks:
            counts[pick] += 1
    out: dict[str, Any] = {
        "answered": answered,
        "options": [
            {"option": o, "count": counts[o], "percent": _pct(counts[o], answered)} for o in options
        ],
    }
    if multi:
        out["avg_picked"] = round(picked / answered, 2) if answered else None
    return out


# 1.500, 1,500 or 1.234.567: a thousands separator, the same all along. A
# leading 0 (0.500) makes it a decimal one.
_THOUSANDS = re.compile(r"[-+]?[1-9]\d{0,2}([.,])\d{3}(?:\1\d{3})*")


def _number(value: Any) -> float | None:
    """A number answer, to two decimals. With both separators the last one
    is the decimal one (1.234,5); a thousands separator alone is left out
    (1.500 is 1500, as written here); a lone comma is a decimal one (1,5)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        number = float(value)
    else:
        text = re.sub(r"\s", "", str(value))
        if "." in text and "," in text:
            decimal = "." if text.rfind(".") > text.rfind(",") else ","
            text = text.replace("," if decimal == "." else ".", "").replace(decimal, ".")
        elif _THOUSANDS.fullmatch(text):
            text = re.sub(r"[.,]", "", text)
        else:
            text = text.replace(",", ".")
        try:
            number = float(text)
        except ValueError:
            return None
    if not math.isfinite(number) or abs(number) > MAX_NUMBER:
        return None
    return round(number, 2)


def _tidy(value: float) -> float | int:
    """20.0 as 20, for the panel and the spreadsheet."""
    return int(value) if float(value).is_integer() else value


def _shown_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")


def numbers_summary(values: list[Any]) -> dict[str, Any]:
    """Average, median, lowest and highest, and how many fall in each range
    (``low`` to ``high``; the same when it's one value): one per value when
    there are few, otherwise six equal ranges."""
    numbers = sorted(n for n in (_number(v) for v in values if _filled(v)) if n is not None)
    if not numbers:
        return {"answered": 0, "avg": None, "median": None, "min": None, "max": None, "buckets": []}
    low, high = numbers[0], numbers[-1]
    distinct = sorted(set(numbers))
    ranges: list[tuple[float, float, int]] = []
    if len(distinct) <= 8:
        counts = Counter(numbers)
        ranges = [(v, v, counts[v]) for v in distinct]
    elif all(n.is_integer() for n in numbers):
        step = math.ceil((high - low + 1) / NUMBER_BUCKETS)
        start = low
        while start <= high:
            end = start + step - 1
            ranges.append((start, end, sum(1 for n in numbers if start <= n <= end)))
            start += step
    else:
        # Six equal ranges, their ends to two decimals like the answers; the
        # last one takes the highest.
        width = (high - low) / NUMBER_BUCKETS
        ends = [low, *(round(low + i * width, 2) for i in range(1, NUMBER_BUCKETS)), high]
        for i in range(NUMBER_BUCKETS):
            start, end = ends[i], ends[i + 1]
            last = i == NUMBER_BUCKETS - 1
            ranges.append(
                (start, end, sum(1 for n in numbers if start <= n < end or (last and n == end)))
            )
    return {
        "answered": len(numbers),
        "avg": _tidy(round(fmean(numbers), 2)),
        "median": _tidy(round(median(numbers), 2)),
        "min": _tidy(low),
        "max": _tidy(high),
        "buckets": [
            {"low": _tidy(a), "high": _tidy(b), "count": n, "percent": _pct(n, len(numbers))}
            for a, b, n in ranges
        ],
    }


def _day(value: Any) -> date | None:
    text = str(value).strip()
    if text.isdigit() and len(text) >= 10:
        # Older Flows send a date as milliseconds since 1970.
        try:
            return datetime.fromtimestamp(int(text) / 1000, tz=UTC).date()
        except (ValueError, OverflowError, OSError):
            return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def dates_summary(values: list[Any]) -> dict[str, Any]:
    """The first and last date given, and how many fall in each month."""
    days = [d for d in (_day(v) for v in values if _filled(v)) if d is not None]
    if not days:
        return {"answered": 0, "earliest": None, "latest": None, "by_month": []}
    months = Counter(d.strftime("%Y-%m") for d in days)
    return {
        "answered": len(days),
        "earliest": min(days).isoformat(),
        "latest": max(days).isoformat(),
        "by_month": [
            {"month": m, "count": n, "percent": _pct(n, len(days))}
            for m, n in sorted(months.items())
        ],
    }


def _plain(text: str) -> str:
    """For telling repeated answers apart: no case, accents or extra spaces."""
    folded = unicodedata.normalize("NFKD", text.casefold())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", folded).strip(" .,;:!¡?¿")


def texts_summary(values: list[Any], *, kind: str) -> dict[str, Any]:
    """``values`` newest first. The answers given more than once (written
    the same way, give or take case and accents; shown as written most
    often, or as the latest on a tie) and the latest ones; for emails,
    their domains instead; for phones, only how many."""
    texts = [str(v).strip() for v in values if _filled(v)]
    out: dict[str, Any] = {"answered": len(texts), "distinct": len({_plain(x) for x in texts})}
    if kind == "phone":
        return out
    if kind == "email":
        domains = Counter(x.rsplit("@", 1)[-1].lower() for x in texts if "@" in x)
        out["domains"] = [
            {"value": d, "count": n, "percent": _pct(n, len(texts))}
            for d, n in domains.most_common(TOP_DOMAINS)
        ]
        return out
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    for text in texts:
        groups[_plain(text)][text] += 1
    repeated = sorted(
        ((sum(c.values()), c.most_common(1)[0][0]) for c in groups.values() if sum(c.values()) > 1),
        key=lambda item: (-item[0], item[1]),
    )
    out["top"] = [
        {"value": v, "count": n, "percent": _pct(n, len(texts))} for n, v in repeated[:TOP_TEXTS]
    ]
    out["recent"] = texts[:RECENT_TEXTS]
    return out


def question_summary(question: dict[str, Any], values: list[Any]) -> dict[str, Any]:
    """A question and what its answers say, by its type. ``values`` are the
    question's answers in the period, newest first (``None`` when left
    empty)."""
    kind = str(question.get("type") or "text")
    total = len(values)
    if kind in ("choice", "multi"):
        options = [str(o) for o in question.get("options") or []]
        summary = options_summary(options, values, multi=kind == "multi")
    elif kind == "number":
        summary = numbers_summary(values)
    elif kind == "date":
        summary = dates_summary(values)
    else:
        summary = texts_summary(values, kind=kind)
    answered = summary["answered"]
    return {
        "key": question.get("key"),
        "label": question.get("label"),
        "type": kind,
        "required": bool(question.get("required")),
        **summary,
        "skipped": total - answered,
        "answered_rate": _pct(answered, total),
    }


# ---------------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------------
def range_label(bucket: dict[str, Any], locale: str) -> str:
    """A number range as the table writes it: "18" or "De 18 a 24" (not
    "18-24", which a spreadsheet reads as a date)."""
    low, high = _shown_number(bucket["low"]), _shown_number(bucket["high"])
    return low if low == high else t(locale, "survey_stats.range", low=low, high=high)


def source_label(source: dict[str, Any], locale: str) -> str:
    key = str(source.get("key") or "")
    if key.startswith(CAMPAIGN_SOURCE):
        return t(locale, "survey_stats.source.campaign", title=source.get("label") or key)
    return t(locale, f"survey_stats.source.{key}")


def breakdown_rows(stats: dict[str, Any], locale: str) -> list[dict[str, Any]]:
    """Everything as ``{section, item, value, percent}`` rows: the funnel,
    the answers, how long they take, each source (only the one picked, if
    any) and each question. The panel shows them and the export writes
    them."""
    rows: list[dict[str, Any]] = []

    def add(section: str, item: str, value: Any, percent: float | None = None) -> None:
        rows.append({"section": section, "item": item, "value": value, "percent": percent})

    funnel = stats["funnel"]
    sends = t(locale, "survey_stats.section.sends")
    add(sends, t(locale, "survey_stats.messages"), funnel["messages"])
    add(
        sends,
        t(locale, "survey_stats.failed"),
        funnel["failed"],
        _pct(funnel["failed"], funnel["messages"]),
    )
    add(sends, t(locale, "survey_stats.reached"), funnel["reached"])
    add(sends, t(locale, "survey_stats.delivered"), funnel["delivered"], funnel["delivery_rate"])
    add(sends, t(locale, "survey_stats.read"), funnel["read"], funnel["read_rate"])
    add(sends, t(locale, "survey_stats.answered"), funnel["answered"], funnel["response_rate"])
    add(
        sends,
        t(locale, "survey_stats.pending"),
        funnel["pending"],
        _pct(funnel["pending"], funnel["reached"]),
    )

    got = t(locale, "survey_stats.section.answers")
    add(got, t(locale, "survey_stats.answers_total"), stats["answers"]["total"])
    add(got, t(locale, "survey_stats.answers_contacts"), stats["answers"]["contacts"])

    timing = stats["timing"]
    if timing["measured"]:
        when = t(locale, "survey_stats.section.timing")
        add(when, t(locale, "survey_stats.median_minutes"), timing["median_minutes"])
        for key in ("within_hour", "within_day", "later"):
            add(
                when,
                t(locale, f"survey_stats.{key}"),
                timing[key],
                _pct(timing[key], timing["measured"]),
            )

    picked = (stats.get("filters") or {}).get("source")
    for source in stats["sources"]:
        if picked and source["key"] != picked:
            continue
        section = t(locale, "survey_stats.section.source", source=source_label(source, locale))
        add(section, t(locale, "survey_stats.reached"), source["reached"])
        add(
            section, t(locale, "survey_stats.answered"), source["answered"], source["response_rate"]
        )
        add(section, t(locale, "survey_stats.answers_total"), source["answers"])

    for question in stats.get("questions") or []:
        _question_rows(question, locale, add)
    return rows


def _question_rows(question: dict[str, Any], locale: str, add: Any) -> None:
    label = str(question.get("label") or question.get("key") or "")
    total = question["answered"] + question["skipped"]
    add(
        label,
        t(locale, "survey_stats.answered_question"),
        question["answered"],
        question["answered_rate"],
    )
    if question["skipped"]:
        add(
            label,
            t(locale, "survey_stats.skipped"),
            question["skipped"],
            _pct(question["skipped"], total),
        )
    kind = question["type"]
    if kind in ("choice", "multi"):
        for option in question["options"]:
            add(label, option["option"], option["count"], option["percent"])
        if kind == "multi" and question.get("avg_picked") is not None:
            add(label, t(locale, "survey_stats.avg_picked"), question["avg_picked"])
    elif kind == "number" and question["answered"]:
        for key in ("avg", "median", "min", "max"):
            add(label, t(locale, f"survey_stats.{key}"), question[key])
        for bucket in question["buckets"]:
            add(label, range_label(bucket, locale), bucket["count"], bucket["percent"])
    elif kind == "date" and question["answered"]:
        add(label, t(locale, "survey_stats.earliest"), question["earliest"])
        add(label, t(locale, "survey_stats.latest"), question["latest"])
        for month in question["by_month"]:
            add(label, month["month"], month["count"], month["percent"])
    else:
        if question["answered"]:
            add(label, t(locale, "survey_stats.distinct"), question["distinct"])
        for item in question.get("domains") or []:
            add(label, item["value"], item["count"], item["percent"])
        for item in question.get("top") or []:
            add(label, item["value"], item["count"], item["percent"])


def breakdown_table(stats: dict[str, Any], locale: str) -> tuple[list[str], list[list[Any]]]:
    """:func:`breakdown_rows` as spreadsheet rows (headers, rows)."""
    return (
        [
            t(locale, "survey_stats.col.section"),
            t(locale, "survey_stats.col.item"),
            t(locale, "survey_stats.col.value"),
            t(locale, "survey_stats.col.percent"),
        ],
        [
            [
                r["section"],
                r["item"],
                "" if r["value"] is None else r["value"],
                "" if r["percent"] is None else r["percent"],
            ]
            for r in stats["breakdown"]
        ],
    )


__all__ = [
    "CAMPAIGN_SOURCE",
    "SOURCE_CHAT",
    "SOURCE_INSTAGRAM",
    "SOURCE_OTHER",
    "Answer",
    "Filters",
    "Send",
    "answers_in",
    "breakdown_rows",
    "breakdown_table",
    "campaign_labels",
    "campaign_source",
    "dates_summary",
    "filters_for_agent",
    "filters_from_query",
    "numbers_summary",
    "options_summary",
    "overview",
    "question_summary",
    "range_label",
    "sends_of",
    "source_label",
    "texts_summary",
]
