"""Per-channel Graph API host selection (I.10d).

Facebook Login publishes via ``graph.facebook.com``; Instagram Login via
``graph.instagram.com``. Rather than thread a base URL through every
client call, the service sets a task-local host for the duration of an
operation and the clients read it via :func:`graph_base`.

The default is ``graph.facebook.com`` so every existing call site (and
every channel without an explicit ``login_type``) behaves exactly as
before — Instagram Login is strictly additive.

ContextVars are task-local: FastAPI runs each request in its own task,
and the worker runs each job in its own task, so concurrent operations
never clobber each other's host.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from contextvars import ContextVar

import httpx

from app.core.config import get_settings

_DEFAULT_HOST = "graph.facebook.com"
_INSTAGRAM_HOST = "graph.instagram.com"

# Meta's «too many calls»: of the app, the person, the page or the account.
RATE_LIMIT_CODES = frozenset({"4", "17", "32", "613", "80001", "80002"})

_host_var: ContextVar[str | None] = ContextVar(
    "ig_graph_host", default=None
)


def host_for_login_type(login_type: str | None) -> str:
    """``graph.instagram.com`` for Instagram Login, else the default
    Facebook host (covers ``facebook`` + legacy/None channels)."""
    return _INSTAGRAM_HOST if login_type == "instagram" else _DEFAULT_HOST


PRODUCT_NOT_ON_ACCOUNT_SUBCODE = 2018320
PRODUCT_NOT_ON_ACCOUNT_TEXT = (
    "Instagram no encuentra esos productos en esta cuenta: el catálogo "
    "tiene que estar conectado a la cuenta de Instagram (Commerce Manager → Tiendas)."
)


def meta_error_text(resp: httpx.Response) -> str:
    """What Meta said about a refused call, for the person who sent it."""
    try:
        error = resp.json().get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    # F21: a product template whose products aren't in a catalogue linked to
    # the Instagram account (Commerce Manager → shop) gets this subcode.
    if error.get("error_subcode") == PRODUCT_NOT_ON_ACCOUNT_SUBCODE:
        return PRODUCT_NOT_ON_ACCOUNT_TEXT
    return str(
        error.get("error_user_msg")
        or error.get("message")
        or f"Meta respondió {resp.status_code}"
    )


async def fetch_contact_name(
    *, user_id: str, access_token: str, fields: str
) -> str | None:
    """The name Meta shows for someone who wrote to a Page or an account.

    ``None`` when Meta won't say: before App Review it answers only for
    people with a role on the app. The caller keeps its placeholder.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{graph_base()}/{user_id}",
                params={"fields": fields, "access_token": access_token},
            )
        data = resp.json() if resp.status_code < 400 else {}
    except (httpx.HTTPError, ValueError):
        return None
    return data.get("name") or data.get("username") or None


async def fetch_follows(*, user_id: str, access_token: str) -> bool:
    """Whether somebody follows the account. Meta says it once they wrote to
    it or tapped a button; when it doesn't, no."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{graph_base()}/{user_id}",
                params={"fields": "is_user_follow_business", "access_token": access_token},
            )
        data = resp.json() if resp.status_code < 400 else {}
    except (httpx.HTTPError, ValueError):
        return False
    return isinstance(data, dict) and data.get("is_user_follow_business") is True


def graph_base() -> str:
    """The Graph API base URL for the current task's host."""
    host = _host_var.get() or _DEFAULT_HOST
    return f"https://{host}/{get_settings().meta_graph_api_version}"


@contextlib.contextmanager
def graph_host(host: str | None) -> Iterator[None]:
    """Set the Graph host for the duration of the block, then restore."""
    token = _host_var.set(host)
    try:
        yield
    finally:
        _host_var.reset(token)


__all__ = [
    "RATE_LIMIT_CODES",
    "fetch_follows",
    "graph_base",
    "graph_host",
    "host_for_login_type",
]
