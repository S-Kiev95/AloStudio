"""A JSONB column whose contents are encrypted at rest.

The column still holds JSON, but only ``{"_enc": "<Fernet token>"}``: the
real value is encrypted with a key derived from ``secret_key`` and a
per-column purpose, so a database dump or a read-only SQL session does not
expose third-party tokens. Code that uses the model sees the plain dict.

Rows written before the column was encrypted (a plain dict without
``_enc``) are read as they are and encrypted the next time they are saved.
A value that no longer decrypts (``secret_key`` changed) reads as ``{}``:
the integration then asks to be connected again instead of crashing.
Assign a new dict to change the value; changes made inside the dict are not
tracked, the same as a plain JSONB column.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings

log = logging.getLogger(__name__)

MARKER = "_enc"


def fernet_for(purpose: str) -> Fernet:
    """A Fernet key for one use, derived from ``secret_key``."""
    digest = hashlib.sha256(f"{purpose}:".encode() + get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def seal(purpose: str, value: dict[str, Any]) -> dict[str, str]:
    token = fernet_for(purpose).encrypt(json.dumps(value, separators=(",", ":")).encode())
    return {MARKER: token.decode()}


def is_sealed(stored: Any) -> bool:
    return isinstance(stored, dict) and set(stored) == {MARKER}


def unseal(purpose: str, stored: Any) -> dict[str, Any]:
    if stored is None:
        return {}
    if not is_sealed(stored):
        return dict(stored)
    try:
        value = json.loads(fernet_for(purpose).decrypt(stored[MARKER].encode()))
    except (InvalidToken, ValueError):
        log.warning("encrypted_json.unreadable purpose=%s", purpose)
        return {}
    return value if isinstance(value, dict) else {}


class EncryptedJSON(TypeDecorator[dict[str, Any]]):
    """JSONB holding an encrypted dict; ``purpose`` separates the keys."""

    impl = JSONB
    cache_ok = True

    def __init__(self, purpose: str) -> None:
        super().__init__()
        self.purpose = purpose

    def process_bind_param(self, value: dict[str, Any] | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        return seal(self.purpose, value)

    def process_result_value(self, value: Any, dialect: Dialect) -> dict[str, Any]:
        return unseal(self.purpose, value)


__all__ = ["MARKER", "EncryptedJSON", "fernet_for", "is_sealed", "seal", "unseal"]
