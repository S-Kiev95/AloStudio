"""The dates in what the business wrote, worked out for the voice AI (F7).

The live models don't compare dates: with «cerrados del 19 de diciembre al 17
de enero. No derives a personas» in their instructions, they passed calls to
people in December and still said it was closed the day it reopened. So the
code says what is over and which closing is on today.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from app.domains.decisions.local import MONTHS

# «17 de enero de 2027», «17 de enero», «octubre 2026», «17/1/2027».
_DATE = re.compile(
    rf"\b(?:(\d{{1,2}})[º°]? de )?({'|'.join(MONTHS)}|setiembre)(?: (?:del? )?(\d{{4}}))?\b"
    r"|\b(\d{1,2})/(\d{1,2})/(\d{4})\b",
    re.IGNORECASE,
)
# What comes right before the last day of a period: «hasta el viernes», or
# «al», with the first day when it is only a number («del 24 al 26 de …»).
_UNTIL = re.compile(r"(?:\b(\d{1,2}) al|\b(?:al|hasta))(?: el)?(?: \w+)? $", re.IGNORECASE)
_SENTENCE = re.compile(r"[.:!?] ")
_CLOSED = re.compile(
    r"\b(?:cerrad|cerram|cerrar|cierr|licencia|feriado|receso|vacacion|no abri|no aten)",
    re.IGNORECASE,
)
_NO_HANDOFF = re.compile(
    r"\bno (?:se |l[oae]s? )?(?:deriv|transf|pas(?:e|es|en|ar)\b)", re.IGNORECASE
)


def _day(found: re.Match[str], today: date) -> date | None:
    """The day it names; for a whole month, its last one."""
    day, name, year, d, m, y = found.groups()
    try:
        if d:
            return date(int(y), int(m), int(d))
        month = MONTHS.index(name.lower().replace("setiembre", "septiembre")) + 1
        if day and year:
            return date(int(year), month, int(day))
        if day:  # without the year, the nearest one
            near = [date(today.year + n, month, int(day)) for n in (-1, 0, 1)]
            return min(near, key=lambda one: abs(one - today))
        if year:
            return date(int(year) + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    except ValueError:
        pass
    return None


def mark_past(text: str, today: date) -> str:
    """Say next to each date that it is over."""

    def mark(found: re.Match[str]) -> str:
        day = _day(found, today)
        return f"{found[0]} (ya pasó)" if day and day < today else found[0]

    return _DATE.sub(mark, text)


def _first_day(number: str, end: date) -> date | None:
    """The 24 of «del 24 al 26 de diciembre», the 28 of «del 28 al 3 de enero»."""
    month = end if int(number) <= end.day else end.replace(day=1) - timedelta(days=1)
    try:
        return month.replace(day=int(number))
    except ValueError:
        return None


def settle(text: str, today: date) -> tuple[str, list[str]]:
    """What the business wrote, as it stands today, and the closings on
    today. A notice that held until a day already gone is only that: the rest
    («no derives en esas fechas») went with it."""
    lines, closings = [], []
    for line in text.split("\n"):
        dates = [(found, day) for found in _DATE.finditer(line) if (day := _day(found, today))]
        now = mark_past(line, today)
        for n, (found, end) in enumerate(dates):
            until = _UNTIL.search(line, 0, found.start())
            if until is None:
                continue
            if end < today:
                if any(day > today for _, day in dates[n + 1 :]):
                    continue
                starts = [m.end() for m in _SENTENCE.finditer(line, 0, found.start())]
                now = f"{line[: starts[-1] if starts else 0]}Terminó el {found[0]}."
                break
            start = _first_day(until[1], end) if until[1] else None
            if n and until.start() - dates[n - 1][0].end() <= 3:
                start = dates[n - 1][1]
            if _CLOSED.search(line) and (start is None or start <= today):
                closings.append(line.removeprefix("- "))
                break
        lines.append(now)
    return "\n".join(lines), closings


def no_handoff(closings: list[str]) -> bool:
    """Whether the business said not to pass anybody to a person meanwhile."""
    return any(_NO_HANDOFF.search(closing) for closing in closings)
