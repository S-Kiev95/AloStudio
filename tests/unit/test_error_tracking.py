from types import SimpleNamespace
from typing import Any

import pytest
import sentry_sdk

from app.core import error_tracking


def _settings(dsn: str) -> SimpleNamespace:
    return SimpleNamespace(sentry_dsn=dsn, app_env="staging")


def test_off_without_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(error_tracking, "get_settings", lambda: _settings(""))
    called: list[Any] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: called.append(kw))
    assert error_tracking.init_error_tracking("backend") is False
    assert called == []


def test_on_with_dsn_and_nothing_personal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        error_tracking, "get_settings", lambda: _settings("http://k@127.0.0.1:8300/1")
    )
    seen: dict[str, Any] = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: seen.update(kw))
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda *a: None)
    assert error_tracking.init_error_tracking("worker") is True
    assert seen["send_default_pii"] is False
    assert seen["include_local_variables"] is False
    assert seen["max_request_body_size"] == "never"
    assert seen["server_name"] == "worker"
    assert seen["environment"] == "staging"


def test_before_send_scrubs_credentials() -> None:
    event = {
        "message": "GET https://graph.facebook.com/x?access_token=EAAsecretsecretsecretsecret1",
        "exception": {"values": [{"value": "Bearer abc.def.ghi failed"}]},
        "extra": {"count": 3},
    }
    out = error_tracking._before_send(event, {})
    assert "EAAsecret" not in out["message"]
    assert "abc.def.ghi" not in out["exception"]["values"][0]["value"]
    assert out["extra"]["count"] == 3
