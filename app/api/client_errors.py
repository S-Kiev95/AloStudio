"""Errors from the panel (the Next.js frontend) to GlitchTip.

The browser never sees the DSN: the panel posts what broke here and the
backend forwards it with its own Sentry client, tagged
``component=frontend``. Only signed-in people can post, and only a few
reports a minute each, so a page stuck in an error loop can't flood it.

Nothing personal goes along: no user, no query string, and e-mail
addresses and long numbers (phones, documents) are blanked out of the
message and the stack, on top of the usual credential scrubbing.
"""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from app.core.deps import current_user
from app.core.logging import scrub_secrets
from app.domains.users.models import User

router = APIRouter(prefix="/api/v1/client_errors", tags=["client_errors"])

PER_MINUTE = 10
_recent: dict[int, deque[float]] = defaultdict(deque)

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DIGITS_RE = re.compile(r"\+?\d[\d\s-]{6,}\d")


class ClientError(BaseModel):
    message: str = Field(max_length=1000)
    stack: str | None = Field(default=None, max_length=8000)
    path: str = Field(default="", max_length=500)
    source: Literal["boundary", "window", "promise"] = "window"
    digest: str | None = Field(default=None, max_length=100)


def clean(text: str) -> str:
    text = scrub_secrets(text)
    text = _EMAIL_RE.sub("[email]", text)
    return _DIGITS_RE.sub("[number]", text)


def clean_path(path: str) -> str:
    """Just the route: no query or fragment, numbers stay (they're ids)."""
    return path.split("?", 1)[0].split("#", 1)[0]


def allowed(user_id: int, now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    seen = _recent[user_id]
    while seen and now - seen[0] > 60:
        seen.popleft()
    if len(seen) >= PER_MINUTE:
        return False
    seen.append(now)
    return True


def forward(report: ClientError) -> bool:
    """Send it to GlitchTip; ``False`` when reporting is off."""
    try:
        import sentry_sdk
    except ImportError:
        return False
    if not sentry_sdk.is_initialized():
        return False
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("component", "frontend")
        scope.set_tag("source", report.source)
        scope.set_tag("path", clean_path(report.path))
        scope.set_context(
            "panel",
            {
                "stack": clean(report.stack or ""),
                "digest": report.digest,
            },
        )
        sentry_sdk.capture_message(clean(report.message), level="error")
    return True


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def report_client_error(
    report: ClientError,
    user: User = Depends(current_user),
) -> Response:
    if allowed(user.id):
        forward(report)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
