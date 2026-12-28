"""What an installation gets when its environment doesn't say otherwise."""

from __future__ import annotations

import pytest

from app.core.config import Settings, get_settings
from app.main import create_app

pytestmark = pytest.mark.unit


def test_webhook_signatures_are_checked():
    assert Settings.model_fields["meta_verify_webhook_signature"].default is True
    assert Settings.model_fields["twilio_verify_signature"].default is True


@pytest.mark.parametrize(("env", "shown"), [("local", True), ("staging", False), ("prod", False)])
def test_the_api_docs_are_only_for_developing(monkeypatch, env, shown):
    monkeypatch.setattr(get_settings(), "app_env", env)
    paths = {getattr(route, "path", None) for route in create_app().routes}
    assert [path in paths for path in ("/openapi.json", "/docs", "/redoc")] == [shown] * 3
