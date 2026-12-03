"""Notification times are UTC without a zone; the API's unix seconds must
not depend on the server's time zone (staging is CET, CTC is -03)."""

from __future__ import annotations

import time
from datetime import UTC, datetime

import pytest

from app.domains.notifications.presenters import _unix


@pytest.mark.parametrize("zone", ["UTC", "Europe/Berlin", "America/Montevideo"])
def test_a_naive_notification_time_is_read_as_utc(monkeypatch, zone):
    if not hasattr(time, "tzset"):
        pytest.skip("no tzset on this platform")
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        aware = datetime(2026, 12, 3, 16, 11, 51, tzinfo=UTC)
        assert _unix(aware.replace(tzinfo=None)) == int(aware.timestamp())
        assert _unix(aware) == int(aware.timestamp())
        assert _unix(None) is None
    finally:
        monkeypatch.delenv("TZ", raising=False)
        time.tzset()


def test_a_naive_time_matches_its_utc_seconds():
    assert _unix(datetime(1970, 1, 1, 0, 1)) == 60
