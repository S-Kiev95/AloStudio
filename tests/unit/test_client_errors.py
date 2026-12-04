from __future__ import annotations

from typing import Any

import pytest

from app.api import client_errors
from app.api.client_errors import ClientError, allowed, clean, clean_path, forward


def test_clean_blanks_emails_numbers_and_tokens() -> None:
    text = clean("fallo con ana@ejemplo.com tel +598 99 123 456 access_token=abc123 en fila 42")
    assert "ana@ejemplo.com" not in text and "[email]" in text
    assert "99 123 456" not in text and "[number]" in text
    assert "abc123" not in text
    assert "fila 42" in text


def test_clean_path_drops_query_and_fragment() -> None:
    assert clean_path("/accounts/1/contacts?q=ana@x.com#top") == "/accounts/1/contacts"


def test_allowed_caps_each_person_per_minute() -> None:
    client_errors._recent.clear()
    assert all(allowed(7, now=100.0) for _ in range(client_errors.PER_MINUTE))
    assert not allowed(7, now=110.0)
    assert allowed(8, now=110.0)
    assert allowed(7, now=161.0)


def test_forward_is_a_no_op_without_reporting() -> None:
    assert forward(ClientError(message="boom")) is False


def test_forward_tags_it_as_the_panel(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentry_sdk

    captured: dict[str, Any] = {}

    class Scope:
        def __enter__(self) -> Scope:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def set_tag(self, key: str, value: str) -> None:
            captured.setdefault("tags", {})[key] = value

        def set_context(self, key: str, value: dict[str, Any]) -> None:
            captured[key] = value

    monkeypatch.setattr(sentry_sdk, "is_initialized", lambda: True)
    monkeypatch.setattr(sentry_sdk, "new_scope", Scope)
    monkeypatch.setattr(
        sentry_sdk, "capture_message", lambda msg, level: captured.update(msg=msg, level=level)
    )
    report = ClientError(
        message="no anda para ana@ejemplo.com",
        stack="at x (page.js:1)",
        path="/accounts/1/inbox?x=1",
        source="boundary",
    )
    assert forward(report) is True
    assert captured["tags"] == {
        "component": "frontend",
        "source": "boundary",
        "path": "/accounts/1/inbox",
    }
    assert captured["msg"] == "no anda para [email]"
    assert captured["level"] == "error"
    assert captured["panel"]["stack"] == "at x (page.js:1)"
