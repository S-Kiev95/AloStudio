"""Who a complainant said they are, against their contact card.

A help for the person who reviews the complaint, never a decision: names
are written many ways and a card may be old. ``name`` compares the words of
the names (accents and case aside; one name inside the other matches, so
«Ana Pérez» matches «Ana María Pérez Silva»); ``id`` compares the datum the
business asks for with the field of the card it named (Ajustes → Reclamos).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.domains.complaints.models import MATCH, MISMATCH, UNKNOWN

FIELD_EMAIL = "email"
FIELD_PHONE = "phone"
ATTRIBUTE_PREFIX = "attr:"
# A phone said without its country code still matches its last digits.
PHONE_DIGITS = 8

_WORD = re.compile(r"[a-z0-9]+")


def fold(text: Any) -> str:
    """Lowercase, without accents."""
    plain = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in plain if not unicodedata.combining(c)).lower()


def _words(text: Any) -> set[str]:
    return {w for w in _WORD.findall(fold(text)) if len(w) > 1}


def compare_name(claimed: str, card: str | None) -> str:
    said, known = _words(claimed), _words(card)
    if not said or not known:
        return UNKNOWN
    return MATCH if said <= known or known <= said else MISMATCH


def _alnum(text: Any) -> str:
    return "".join(_WORD.findall(fold(text)))


def compare_id(claimed: str, card: Any, field: str) -> str:
    if card is None or not str(card).strip():
        return UNKNOWN
    if field == FIELD_EMAIL:
        return MATCH if fold(claimed).strip() == fold(card).strip() else MISMATCH
    if field == FIELD_PHONE:
        said = "".join(ch for ch in str(claimed) if ch.isdigit())
        known = "".join(ch for ch in str(card) if ch.isdigit())
        if len(said) < PHONE_DIGITS or len(known) < PHONE_DIGITS:
            return MATCH if said and said == known else MISMATCH
        return MATCH if said[-PHONE_DIGITS:] == known[-PHONE_DIGITS:] else MISMATCH
    # A document or a customer number: «1.234.567-8» is «12345678».
    return MATCH if _alnum(claimed) and _alnum(claimed) == _alnum(card) else MISMATCH


def card_value(contact: Any, field: str | None) -> Any:
    """The card's value for ``field`` (``email``, ``phone`` or ``attr:<key>``)."""
    if not field or contact is None:
        return None
    if field == FIELD_EMAIL:
        return contact.email
    if field == FIELD_PHONE:
        return contact.phone_number
    if field.startswith(ATTRIBUTE_PREFIX):
        attributes = contact.custom_attributes or {}
        return attributes.get(field[len(ATTRIBUTE_PREFIX) :])
    return None


def check(
    contact: Any, *, claimed_name: str, claimed_id: str, id_field: str | None
) -> tuple[str, dict[str, Any]]:
    """The overall result and each comparison. ``contact`` None: nobody
    proved who they are (a website's chat without a verified email)."""
    if contact is None:
        return UNKNOWN, {"name": UNKNOWN, "id": UNKNOWN, "unproved": True}
    name_card = None if getattr(contact, "is_unnamed", False) else contact.name
    detail: dict[str, Any] = {"name": compare_name(claimed_name, name_card)}
    if id_field:
        detail["id"] = compare_id(claimed_id, card_value(contact, id_field), id_field)
    results = [v for k, v in detail.items() if k in ("name", "id")]
    if MISMATCH in results:
        overall = MISMATCH
    elif MATCH in results:
        overall = MATCH
    else:
        overall = UNKNOWN
    return overall, detail


__all__ = [
    "ATTRIBUTE_PREFIX",
    "FIELD_EMAIL",
    "FIELD_PHONE",
    "card_value",
    "check",
    "compare_id",
    "compare_name",
    "fold",
]
