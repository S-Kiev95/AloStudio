"""What every request goes through: its id, and a limit on its size.

:class:`RequestIdMiddleware` is Rails' ``ActionDispatch::RequestId`` port. It
reads ``X-Request-Id`` from the incoming request (mint a new UUID if
missing), echoes it back on the response, and binds it onto the
structured-log contextvar so every log line emitted during the
request carries the same id.

Ported from:
  reference/chatwoot/config/application.rb
    (config.action_dispatch.request_id is implicit in Rails)

Usage::

    app.add_middleware(RequestIdMiddleware)

Pairs with :mod:`app.core.logging`'s
``structlog.contextvars.merge_contextvars`` processor so the
``request_id`` field appears on every line without manual binding.
"""

from __future__ import annotations

import uuid

import structlog
from starlette.datastructures import Headers
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import ChatwootHTTPException

HEADER_NAME = "X-Request-Id"

# The biggest request we take: a file of ``MAX_UPLOAD_BYTES`` (200 MB) and the
# form around it, which Starlette keeps on disk. Any other body is held in
# memory; the biggest is a question to the Agent with a screenshot and a
# recording.
MAX_FORM_BYTES = 201 * 1024 * 1024
MAX_BODY_BYTES = 32 * 1024 * 1024


class BodyLimitMiddleware:
    """413 for a request over the limit, wherever it was going."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        kind = Headers(scope=scope).get("content-type", "").lower()
        limit = MAX_FORM_BYTES if kind.startswith("multipart/form-data") else MAX_BODY_BYTES
        received = 0

        async def counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received <= limit:
                return message
            # The rest is read and dropped: an answer in the middle of an
            # upload reaches the browser as a broken connection.
            while message.get("more_body"):
                message = await receive()
            raise ChatwootHTTPException(
                status_code=413, detail={"message": "Es demasiado grande para mandarlo."}
            )

        await self.app(scope, counted, send)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Per-request request_id binding."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next
    ) -> Response:
        incoming = request.headers.get(HEADER_NAME)
        # Accept caller-supplied id when present + sane; otherwise mint.
        if incoming and 1 <= len(incoming) <= 255:
            request_id = incoming
        else:
            request_id = str(uuid.uuid4())

        # Bind onto the structlog context for the duration of the
        # request — the ``merge_contextvars`` processor in
        # :mod:`app.core.logging` picks this up and decorates every
        # log entry with it.
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            # Echo back regardless of success/failure.
            structlog.contextvars.clear_contextvars()
        response.headers[HEADER_NAME] = request_id
        return response


__all__ = [
    "HEADER_NAME",
    "MAX_BODY_BYTES",
    "MAX_FORM_BYTES",
    "BodyLimitMiddleware",
    "RequestIdMiddleware",
]
