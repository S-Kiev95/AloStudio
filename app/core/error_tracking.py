"""Unhandled errors to GlitchTip (Sentry-compatible), when ``SENTRY_DSN`` is set.

Nothing personal leaves the server: no request bodies (they hold the
contacts' messages), no cookies or user, no local variables, and every string
goes through the same credential scrubbing as the logs.
"""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.core.logging import scrub_secrets


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return scrub_secrets(value)
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def _before_send(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any]:
    return _scrub(event)


def init_error_tracking(component: str) -> bool:
    """Start reporting for ``component`` (``backend`` or ``worker``).
    ``False`` when there is no DSN or the SDK isn't installed."""
    settings = get_settings()
    if not settings.sentry_dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        server_name=component,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=0.0,
        before_send=_before_send,
    )
    sentry_sdk.set_tag("component", component)
    return True
