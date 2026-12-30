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


# --- EncryptedString / EncryptedKeysJSON (inbox credentials) ----------------

from app.core.encrypted import (  # noqa: E402
    STR_PREFIX,
    EncryptedKeysJSON,
    EncryptedString,
    seal_keys,
    seal_str,
    unseal_keys,
    unseal_str,
)


def test_strings_are_sealed_and_plain_ones_still_read() -> None:
    sealed = seal_str(PURPOSE, "EAAB-token")

    assert sealed.startswith(STR_PREFIX)
    assert "EAAB-token" not in sealed
    assert unseal_str(PURPOSE, sealed) == "EAAB-token"
    assert seal_str(PURPOSE, sealed) == sealed
    assert unseal_str(PURPOSE, "legacy-plain") == "legacy-plain"
    assert seal_str(PURPOSE, "") == ""
    assert unseal_str(PURPOSE, None) is None
    assert unseal_str("other-purpose", sealed) == ""


def test_string_column_type_round_trip() -> None:
    col = EncryptedString(PURPOSE)

    stored = col.process_bind_param("pw", None)  # type: ignore[arg-type]
    assert stored is not None and stored.startswith(STR_PREFIX)
    assert col.process_result_value(stored, None) == "pw"  # type: ignore[arg-type]
    assert col.process_bind_param(None, None) is None  # type: ignore[arg-type]


def test_only_the_secret_keys_are_sealed() -> None:
    keys = ("api_key",)
    cfg = {"api_key": "EAAG-secret", "phone_number_id": "123", "number_health": {"x": 1}}

    sealed = seal_keys(PURPOSE, keys, cfg)

    assert sealed["phone_number_id"] == "123"
    assert sealed["number_health"] == {"x": 1}
    assert sealed["api_key"].startswith(STR_PREFIX)
    assert cfg["api_key"] == "EAAG-secret"  # the caller's dict is untouched
    assert unseal_keys(PURPOSE, keys, sealed) == cfg

    col = EncryptedKeysJSON(PURPOSE, keys)
    assert col.process_result_value(col.process_bind_param(cfg, None), None) == cfg  # type: ignore[arg-type]
    assert col.process_bind_param(None, None) is None  # type: ignore[arg-type]


# --- EncryptedText / EncryptedAnyJSON (the Agent's chats) -------------------

from app.core.encrypted import EncryptedAnyJSON, EncryptedText  # noqa: E402


def test_what_people_write_is_always_sealed() -> None:
    col = EncryptedText(PURPOSE)

    # Even what looks sealed already: they can write anything.
    for written in ("Hola", "enc: así empieza mi mensaje"):
        stored = col.process_bind_param(written, None)  # type: ignore[arg-type]
        assert stored is not None and stored.startswith(STR_PREFIX) and stored != written
        assert col.process_result_value(stored, None) == written  # type: ignore[arg-type]
    assert col.process_result_value("de antes", None) == "de antes"  # type: ignore[arg-type]
    assert col.process_bind_param(None, None) is None  # type: ignore[arg-type]


def test_any_json_value_is_sealed_whole() -> None:
    col = EncryptedAnyJSON(PURPOSE)

    for value in ([{"name": "gmail_read"}], {"a": 1}, []):
        stored = col.process_bind_param(value, None)  # type: ignore[arg-type]
        assert is_sealed(stored)
        assert "gmail_read" not in stored[MARKER]
        assert col.process_result_value(stored, None) == value  # type: ignore[arg-type]
    assert col.process_bind_param(None, None) is None  # type: ignore[arg-type]
    # From before the encryption, and with another key.
    assert col.process_result_value([1, 2], None) == [1, 2]  # type: ignore[arg-type]
    foreign = EncryptedAnyJSON("other-purpose").process_bind_param([1], None)  # type: ignore[arg-type]
    assert col.process_result_value(foreign, None) is None  # type: ignore[arg-type]
