"""Columns whose contents are encrypted at rest.

``EncryptedJSON`` (a whole JSONB value), ``EncryptedString`` (a text column)
and ``EncryptedKeysJSON`` (only some keys of a JSONB value, so the other
keys can still be searched with SQL) share one scheme. ``EncryptedText`` and
``EncryptedAnyJSON`` are the same for what people write and for a JSON value
that isn't always a dict (the Agent's chats).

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

A text value is stored as ``enc:<Fernet token>``; one without the prefix
is a legacy plain value and is read as it is. An empty string stays empty.
A text value that no longer decrypts reads as ``""``.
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
from sqlalchemy.types import String, Text, TypeDecorator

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


STR_PREFIX = "enc:"


def seal_str(purpose: str, value: str) -> str:
    """``value`` encrypted, or as it is when empty or already sealed."""
    if not value or value.startswith(STR_PREFIX):
        return value
    return STR_PREFIX + fernet_for(purpose).encrypt(value.encode()).decode()


def unseal_str(purpose: str, stored: str | None) -> str | None:
    if stored is None or not stored.startswith(STR_PREFIX):
        return stored
    try:
        return fernet_for(purpose).decrypt(stored[len(STR_PREFIX) :].encode()).decode()
    except (InvalidToken, ValueError):
        log.warning("encrypted_str.unreadable purpose=%s", purpose)
        return ""


class EncryptedString(TypeDecorator[str]):
    """A text column holding an encrypted string."""

    impl = String
    cache_ok = True

    def __init__(self, purpose: str) -> None:
        super().__init__()
        self.purpose = purpose

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        return None if value is None else seal_str(self.purpose, value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        return unseal_str(self.purpose, value)


class EncryptedText(EncryptedString):
    """An ``EncryptedString`` for what people write: always encrypted, even
    when the text itself starts with ``enc:``."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if not value:
            return value
        return STR_PREFIX + fernet_for(self.purpose).encrypt(value.encode()).decode()


class EncryptedAnyJSON(TypeDecorator[Any]):
    """JSONB holding any encrypted value (a list too); None stays None, and
    so reads a value that no longer decrypts."""

    impl = JSONB
    cache_ok = True

    def __init__(self, purpose: str) -> None:
        super().__init__()
        self.purpose = purpose

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None:
            return None
        token = fernet_for(self.purpose).encrypt(json.dumps(value, separators=(",", ":")).encode())
        return {MARKER: token.decode()}

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        if not is_sealed(value):
            return value
        try:
            return json.loads(fernet_for(self.purpose).decrypt(value[MARKER].encode()))
        except (InvalidToken, ValueError):
            log.warning("encrypted_json.unreadable purpose=%s", self.purpose)
            return None


def seal_keys(purpose: str, keys: tuple[str, ...], value: dict[str, Any]) -> dict[str, Any]:
    """A copy of ``value`` with the string values under ``keys`` encrypted."""
    out = dict(value)
    for key in keys:
        if isinstance(out.get(key), str):
            out[key] = seal_str(purpose, out[key])
    return out


def unseal_keys(purpose: str, keys: tuple[str, ...], stored: dict[str, Any]) -> dict[str, Any]:
    out = dict(stored)
    for key in keys:
        if isinstance(out.get(key), str):
            out[key] = unseal_str(purpose, out[key])
    return out


class EncryptedKeysJSON(TypeDecorator[dict[str, Any]]):
    """JSONB where only the values under ``keys`` are encrypted: the rest
    stays plain so SQL can still filter on it."""

    impl = JSONB
    cache_ok = True

    def __init__(self, purpose: str, keys: tuple[str, ...]) -> None:
        super().__init__()
        self.purpose = purpose
        self.keys = keys

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if not isinstance(value, dict):
            return value
        return seal_keys(self.purpose, self.keys, value)

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        if not isinstance(value, dict):
            return value
        return unseal_keys(self.purpose, self.keys, value)


__all__ = [
    "MARKER",
    "STR_PREFIX",
    "EncryptedAnyJSON",
    "EncryptedJSON",
    "EncryptedKeysJSON",
    "EncryptedString",
    "EncryptedText",
    "fernet_for",
    "is_sealed",
    "seal",
    "seal_keys",
    "seal_str",
    "unseal",
    "unseal_keys",
    "unseal_str",
]
