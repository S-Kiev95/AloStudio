"""EncryptedJSON: what a credentials column stores and reads back."""

from __future__ import annotations

from app.core.encrypted import MARKER, EncryptedJSON, is_sealed, seal, unseal

PURPOSE = "test-purpose"


def test_seal_hides_the_value_and_unseal_restores_it() -> None:
    sealed = seal(PURPOSE, {"refresh_token": "SECRET-REFRESH"})

    assert is_sealed(sealed)
    assert "SECRET-REFRESH" not in sealed[MARKER]
    assert unseal(PURPOSE, sealed) == {"refresh_token": "SECRET-REFRESH"}


def test_plain_rows_from_before_encryption_still_read() -> None:
    assert unseal(PURPOSE, {"bot_token": "123:abc"}) == {"bot_token": "123:abc"}
    assert unseal(PURPOSE, {}) == {}
    assert unseal(PURPOSE, None) == {}


def test_another_purpose_cannot_read_it() -> None:
    sealed = seal(PURPOSE, {"access_token": "A"})

    assert unseal("other-purpose", sealed) == {}


def test_column_type_round_trip() -> None:
    column = EncryptedJSON(PURPOSE)

    stored = column.process_bind_param({"access_token": "A"}, dialect=None)  # type: ignore[arg-type]

    assert is_sealed(stored)
    assert column.process_result_value(stored, dialect=None) == {"access_token": "A"}  # type: ignore[arg-type]
    assert column.process_bind_param(None, dialect=None) is None  # type: ignore[arg-type]
