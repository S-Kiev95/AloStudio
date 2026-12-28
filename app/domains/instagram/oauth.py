"""Instagram OAuth — token exchange HTTP client (I.10).

Pure functions for the **Facebook Login** flow (host
``graph.facebook.com``). Like the rest of the IG clients they never
raise — every call returns a structured result so the connect service
can drive the handshake deterministically.

Handshake (Facebook Login):

  1. Redirect the admin to the login dialog (:func:`build_facebook_login_url`).
  2. Meta redirects back with ``?code`` → :func:`exchange_code_for_token`
     (short-lived user token).
  3. :func:`exchange_for_long_lived` → ~60-day user token.
  4. :func:`list_pages` → the Pages + their (non-expiring) page tokens +
     linked IG business account.
  5. :func:`get_page_ig_account` — fallback when the page didn't expand
     ``instagram_business_account`` inline.

App credentials come from ``settings.meta_app_id`` / ``meta_app_secret``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Facebook Login scopes: every capability this integration offers has to
# be asked for here, and a missing one fails at *use*, not at connect —
# the channel connects, reports success, and then one feature is quietly
# dead. Twice in two days:
#
#   ``instagram_manage_messages`` + ``pages_messaging`` (until 2026-08-21)
#       → DMs could neither be read nor sent.
#   ``instagram_manage_contents`` (until 2026-08-22)
#       → delete answered "(#10) Insufficient permissions" while
#         ``can_delete_media`` cheerfully said the connection supports it.
#
# Both hid behind the same accident: the first Page we ever connected got
# its token minted by hand, with scopes nobody had written down.
#
# ``pages_manage_metadata`` + ``pages_messaging`` are also what the Page
# subscription below requires.
FACEBOOK_LOGIN_SCOPES: tuple[str, ...] = (
    "instagram_basic",
    "instagram_content_publish",
    "instagram_manage_comments",
    "instagram_manage_insights",
    "instagram_manage_messages",
    # DELETE /{ig-media-id} needs its own permission — without it Meta
    # answers "(#10) Insufficient permissions" and the post stays up,
    # even though `can_delete_media` said the connection supports it.
    "instagram_manage_contents",
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_metadata",
    "pages_messaging",
    "business_management",
)

# Connecting a Facebook Page itself (``facebook.connect_service``): Messenger,
# publishing on the Page and its figures. Same rule as above.
FACEBOOK_PAGE_SCOPES: tuple[str, ...] = (
    "pages_show_list",
    "pages_manage_metadata",
    "pages_messaging",
    "pages_manage_posts",
    "pages_read_engagement",
    # Reactions and comments on the Page's own posts: without it Meta answers
    # "(#10) This endpoint requires the 'pages_read_user_content' permission".
    "pages_read_user_content",
    "read_insights",
    "business_management",
)

# Webhook fields to subscribe a Page to.
#
# **Two vocabularies, and they are not interchangeable.** This edge is on
# the *Page*, so it takes Page/Messenger field names — ``messages``,
# ``message_reads``, ``message_reactions``, ``feed``… The Instagram names
# from Meta's webhook-fields table (``messaging_seen``, ``comments``,
# ``mentions``) belong to the *app-level* ``object=instagram``
# subscription configured in the App Dashboard, and Meta rejects the
# whole call with ``(#100) Param subscribed_fields[n] must be one of {…}``
# if one of them appears here.
#
# Kept to what the receiver actually processes: inbound DMs
# (``incoming.py``), what others send from the Page (``message_echoes``)
# and read receipts (``_process_read_event``). Comments
# and mentions arrive through the app-level Instagram subscription, not
# through this one.
PAGE_WEBHOOK_FIELDS: tuple[str, ...] = (
    "messages",
    "message_echoes",
    "message_reads",
    # F21: a tap on a button inside our message arrives as a postback.
    "messaging_postbacks",
    # F21: reactions to a message.
    "message_reactions",
)

# Instagram Login scopes (the ``instagram_business_*`` family) — no
# Facebook Page required. ``manage_messages`` unlocks the DM inbox (the
# whole point of the channel); DELETE media is still NOT available on
# this flow (Meta API limitation, gated in connect_service).
INSTAGRAM_LOGIN_SCOPES: tuple[str, ...] = (
    "instagram_business_basic",
    "instagram_business_manage_messages",
    "instagram_business_content_publish",
    "instagram_business_manage_comments",
    "instagram_business_manage_insights",
)


# ---------------------------------------------------------------------------
# Result objects
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class OAuthTokenResult:
    ok: bool
    access_token: str | None = None
    expires_in: int | None = None
    error_code: str | None = None
    error_message: str | None = None


@dataclass(slots=True)
class PageInfo:
    id: str
    name: str | None
    access_token: str
    instagram_business_account_id: str | None = None


@dataclass(slots=True)
class PagesResult:
    ok: bool
    pages: list[PageInfo] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None


@dataclass(slots=True)
class InstagramTokenResult:
    """Instagram Login token exchange — carries the IG user id (the
    professional account id we publish to)."""

    ok: bool
    access_token: str | None = None
    user_id: str | None = None
    expires_in: int | None = None
    error_code: str | None = None
    error_message: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _base() -> str:
    return f"https://graph.facebook.com/{get_settings().meta_graph_api_version}"


def _dialog_base() -> str:
    return f"https://www.facebook.com/{get_settings().meta_graph_api_version}"


def _ig_base() -> str:
    """Instagram-Login Graph host (no Facebook Page). Versioned, unlike
    the token endpoints which Meta serves unversioned."""
    return f"https://graph.instagram.com/{get_settings().meta_graph_api_version}"


def _extract_error(resp: httpx.Response) -> tuple[str | None, str | None]:
    """``(code, message)`` out of whichever error shape Meta used.

    The two hosts disagree: graph.facebook.com nests under ``error``,
    while Instagram Login's token endpoint answers flat. Missing the flat
    one meant the raw JSON body travelled all the way to the admin's
    screen as the "reason".
    """
    try:
        payload = resp.json()
    except ValueError:
        return str(resp.status_code), resp.text[:500]
    if not isinstance(payload, dict):
        return str(resp.status_code), resp.text[:500]

    err = payload.get("error")
    if isinstance(err, dict):
        # {"error": {"code": 190, "message": "..."}}
        code = err.get("code")
        message = err.get("message", "")
    elif "error_message" in payload:
        # {"error_type": "OAuthException", "code": 400,
        #  "error_message": "Invalid authorization code"}
        code = payload.get("code") or payload.get("error_type")
        message = payload.get("error_message", "")
    else:
        return str(resp.status_code), resp.text[:500]

    return (
        str(code) if code is not None else str(resp.status_code),
        str(message)[:500],
    )


# ---------------------------------------------------------------------------
# Step 1 — login dialog URL
# ---------------------------------------------------------------------------
def build_facebook_login_url(
    *,
    redirect_uri: str,
    state: str,
    scopes: tuple[str, ...] = FACEBOOK_LOGIN_SCOPES,
    config_id: str | None = None,
) -> str:
    """The Facebook Login dialog URL the admin's browser is sent to.

    With ``config_id`` (a Facebook Login for Business configuration) the
    configuration replaces the scope list, and the code grant has to be
    forced: the code then exchanges for the business's system-user token,
    which doesn't expire and needs no long-lived exchange."""
    settings = get_settings()
    params = {
        "client_id": settings.meta_app_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "response_type": "code",
    }
    if config_id:
        params.update({"config_id": config_id, "override_default_response_type": "true"})
    else:
        params["scope"] = ",".join(scopes)
    return f"{_dialog_base()}/dialog/oauth?{urlencode(params)}"


# ---------------------------------------------------------------------------
# Step 2 — code → short-lived user token
# ---------------------------------------------------------------------------
async def exchange_code_for_token(*, code: str, redirect_uri: str) -> OAuthTokenResult:
    settings = get_settings()
    params = {
        "client_id": settings.meta_app_id,
        "client_secret": settings.meta_app_secret,
        "redirect_uri": redirect_uri,
        "code": code,
    }
    return await _token_get(f"{_base()}/oauth/access_token", params)


# ---------------------------------------------------------------------------
# Step 3 — short → long-lived user token
# ---------------------------------------------------------------------------
async def exchange_for_long_lived(*, short_token: str) -> OAuthTokenResult:
    settings = get_settings()
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": settings.meta_app_id,
        "client_secret": settings.meta_app_secret,
        "fb_exchange_token": short_token,
    }
    return await _token_get(f"{_base()}/oauth/access_token", params)


async def _token_get(url: str, params: dict[str, Any]) -> OAuthTokenResult:
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, params=params)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        return OAuthTokenResult(
            ok=False,
            error_code="transport_error",
            # Use the exception CLASS name, never str(exc), so a secret can
            # never leak into a persisted/surfaced error (IG-2 hardening).
            error_message=type(exc).__name__,
        )
    if resp.status_code >= 400:
        code, message = _extract_error(resp)
        return OAuthTokenResult(ok=False, error_code=code, error_message=message)
    try:
        payload = resp.json()
    except ValueError:
        return OAuthTokenResult(ok=False, error_code="bad_json", error_message=resp.text[:500])
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if not token:
        return OAuthTokenResult(
            ok=False,
            error_code="no_access_token",
            error_message=str(payload)[:500],
        )
    return OAuthTokenResult(
        ok=True,
        access_token=str(token),
        expires_in=payload.get("expires_in"),
    )


# ---------------------------------------------------------------------------
# Step 4 — list pages (+ linked IG accounts)
# ---------------------------------------------------------------------------
async def list_pages(*, user_token: str) -> PagesResult:
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{_base()}/me/accounts",
                params={
                    "fields": "id,name,access_token,instagram_business_account",
                    "limit": 100,
                    "access_token": user_token,
                },
            )
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        return PagesResult(
            ok=False,
            error_code="transport_error",
            # Use the exception CLASS name, never str(exc), so a secret can
            # never leak into a persisted/surfaced error (IG-2 hardening).
            error_message=type(exc).__name__,
        )
    if resp.status_code >= 400:
        code, message = _extract_error(resp)
        return PagesResult(ok=False, error_code=code, error_message=message)
    try:
        payload = resp.json()
    except ValueError:
        return PagesResult(ok=False, error_code="bad_json", error_message=resp.text[:500])
    pages: list[PageInfo] = []
    for raw in (payload.get("data") or []) if isinstance(payload, dict) else []:
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        iba = raw.get("instagram_business_account")
        iba_id = str(iba["id"]) if isinstance(iba, dict) and iba.get("id") else None
        pages.append(
            PageInfo(
                id=str(raw["id"]),
                name=raw.get("name"),
                access_token=str(raw.get("access_token") or ""),
                instagram_business_account_id=iba_id,
            )
        )
    return PagesResult(ok=True, pages=pages)


# ---------------------------------------------------------------------------
# Step 5 — IG account for a page (fallback)
# ---------------------------------------------------------------------------
async def get_page_ig_account(*, page_id: str, page_token: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{_base()}/{page_id}",
                params={
                    "fields": "instagram_business_account",
                    "access_token": page_token,
                },
            )
    except (httpx.RequestError, httpx.TimeoutException):
        return None
    if resp.status_code >= 400:
        return None
    try:
        payload = resp.json()
    except ValueError:
        return None
    iba = payload.get("instagram_business_account") if isinstance(payload, dict) else None
    if isinstance(iba, dict) and iba.get("id"):
        return str(iba["id"])
    return None


# ---------------------------------------------------------------------------
# Instagram Login flow (host graph.instagram.com — no Facebook Page)
# ---------------------------------------------------------------------------
def build_instagram_login_url(*, redirect_uri: str, state: str) -> str:
    """The Instagram Login authorization URL (no Facebook Page needed)."""
    settings = get_settings()
    query = urlencode(
        {
            "client_id": settings.meta_instagram_app_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "response_type": "code",
            "scope": ",".join(INSTAGRAM_LOGIN_SCOPES),
        }
    )
    return f"https://www.instagram.com/oauth/authorize?{query}"


async def exchange_instagram_code(*, code: str, redirect_uri: str) -> InstagramTokenResult:
    """``POST https://api.instagram.com/oauth/access_token`` — code →
    short-lived token + the IG user id."""
    settings = get_settings()
    body = {
        "client_id": settings.meta_instagram_app_id,
        "client_secret": settings.meta_instagram_app_secret,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
        "code": code,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post("https://api.instagram.com/oauth/access_token", data=body)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        return InstagramTokenResult(
            ok=False,
            error_code="transport_error",
            # Use the exception CLASS name, never str(exc), so a secret can
            # never leak into a persisted/surfaced error (IG-2 hardening).
            error_message=type(exc).__name__,
        )
    if resp.status_code >= 400:
        code_s, message = _extract_error(resp)
        return InstagramTokenResult(ok=False, error_code=code_s, error_message=message)
    try:
        payload = resp.json()
    except ValueError:
        return InstagramTokenResult(ok=False, error_code="bad_json", error_message=resp.text[:500])
    # Newer API: flat ``{access_token, user_id, permissions}``.
    # Older: ``{"data": [{...}]}``.
    if (
        isinstance(payload, dict)
        and not payload.get("access_token")
        and isinstance(payload.get("data"), list)
        and payload["data"]
    ):
        payload = payload["data"][0]
    token = payload.get("access_token") if isinstance(payload, dict) else None
    user_id = payload.get("user_id") if isinstance(payload, dict) else None
    if not token or not user_id:
        return InstagramTokenResult(
            ok=False,
            error_code="no_access_token",
            error_message=str(payload)[:500],
        )
    return InstagramTokenResult(ok=True, access_token=str(token), user_id=str(user_id))


async def exchange_instagram_long_lived(*, short_token: str) -> InstagramTokenResult:
    """``GET https://graph.instagram.com/access_token`` with
    ``grant_type=ig_exchange_token`` → ~60-day token."""
    settings = get_settings()
    params = {
        "grant_type": "ig_exchange_token",
        "client_secret": settings.meta_instagram_app_secret,
        "access_token": short_token,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get("https://graph.instagram.com/access_token", params=params)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        return InstagramTokenResult(
            ok=False,
            error_code="transport_error",
            # Use the exception CLASS name, never str(exc), so a secret can
            # never leak into a persisted/surfaced error (IG-2 hardening).
            error_message=type(exc).__name__,
        )
    if resp.status_code >= 400:
        code_s, message = _extract_error(resp)
        return InstagramTokenResult(ok=False, error_code=code_s, error_message=message)
    try:
        payload = resp.json()
    except ValueError:
        return InstagramTokenResult(ok=False, error_code="bad_json", error_message=resp.text[:500])
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if not token:
        return InstagramTokenResult(
            ok=False,
            error_code="no_access_token",
            error_message=str(payload)[:500],
        )
    return InstagramTokenResult(
        ok=True,
        access_token=str(token),
        expires_in=payload.get("expires_in"),
    )


async def refresh_instagram_token(*, access_token: str) -> InstagramTokenResult:
    """``GET https://graph.instagram.com/refresh_access_token`` with
    ``grant_type=ig_refresh_token`` → the same token, valid 60 more days.

    Meta only renews a long-lived token that is still valid and at least
    24 hours old; an expired one has to go through the login again.
    """
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                "https://graph.instagram.com/refresh_access_token",
                params={"grant_type": "ig_refresh_token", "access_token": access_token},
            )
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        return InstagramTokenResult(
            ok=False, error_code="transport_error", error_message=type(exc).__name__
        )
    if resp.status_code >= 400:
        code_s, message = _extract_error(resp)
        return InstagramTokenResult(ok=False, error_code=code_s, error_message=message)
    try:
        payload = resp.json()
    except ValueError:
        return InstagramTokenResult(ok=False, error_code="bad_json")
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if not token:
        return InstagramTokenResult(ok=False, error_code="no_access_token")
    return InstagramTokenResult(
        ok=True, access_token=str(token), expires_in=payload.get("expires_in")
    )


async def fetch_profile(
    *, instagram_id: str, access_token: str, login_type: str
) -> tuple[str | None, str | None]:
    """``(canonical_id, username)`` for the account behind this token.

    **The two ids matter.** An Instagram account answers to both an
    app-scoped id (``28005…``, what the token exchange hands back) and
    its canonical Instagram id (``17841…``, what arrives as the webhook's
    ``entry.id``). Every outbound edge accepts either, so storing the
    wrong one looks like it works — right up until no inbound message
    ever resolves to a channel.

    The username comes back from the same request because the inbox is
    named after it; three inboxes all called "Instagram" are
    indistinguishable in the list, and a numeric id is no better.

    The two flows read this from different places: Instagram Login's
    token is bound to one account (``/me``), while a Page token addresses
    the linked business account by id — and there the id we already hold
    *is* the canonical one.
    """
    if login_type == "instagram":
        url, fields = f"{_ig_base()}/me", "user_id,username"
    else:
        url, fields = f"{_base()}/{instagram_id}", "username"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params={"fields": fields, "access_token": access_token})
    except (httpx.RequestError, httpx.TimeoutException):
        # Class name only — never str(exc) — so a token can't leak.
        return None, None
    if resp.status_code >= 400:
        return None, None
    try:
        payload = resp.json()
    except ValueError:
        return None, None
    if not isinstance(payload, dict):
        return None, None

    username = payload.get("username")
    if login_type == "instagram":
        canonical = payload.get("user_id")
    else:
        canonical = instagram_id
    return (
        str(canonical) if canonical else None,
        str(username) if username else None,
    )


async def subscribe_page_webhooks(*, page_id: str, page_token: str) -> tuple[bool, str | None]:
    """Install our app on the Page's ``subscribed_apps`` edge.

    The Facebook-Login half of this integration delivers Instagram events
    through the **Page**, and Meta only sends them to apps listed on that
    Page. Verifying the callback URL and granting the scopes is not
    enough — without this call the connect reports success and not one
    message ever arrives.

    This was done by hand for the first Page we connected, which is
    exactly why it stayed missing from the code for a month.

    Best-effort: returns ``(ok, error_message)``. The caller records the
    failure rather than undoing an otherwise good connection.
    """
    params = {
        "subscribed_fields": ",".join(PAGE_WEBHOOK_FIELDS),
        "access_token": page_token,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{_base()}/{page_id}/subscribed_apps", params=params)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        # Class name only — never str(exc) — so a token can't leak.
        return False, type(exc).__name__
    if resp.status_code >= 400:
        _code, message = _extract_error(resp)
        return False, message
    try:
        ok = bool(resp.json().get("success"))
    except ValueError:
        return False, "subscribe returned a non-JSON body"
    return (True, None) if ok else (False, "subscribe did not return success")


async def subscribe_instagram_messages(
    *, instagram_id: str, access_token: str
) -> tuple[bool, str | None]:
    """Subscribe our app to the IG account's ``messages`` webhook field
    (``POST /{ig-id}/subscribed_apps?subscribed_fields=messages``).

    Instagram only delivers DM webhooks to apps that appear in the
    account's ``subscribed_apps`` — verifying the callback URL and
    granting ``manage_messages`` is not enough on its own. The
    Instagram-Login connect flow must call this or no inbound DM ever
    reaches the webhook.

    Best-effort: returns ``(ok, error_message)``. The caller logs a
    failure but does not abort the connection (an admin can re-run it).
    """
    # F21: ``messaging_postbacks`` carries the taps on buttons inside a
    # message; quick replies come with ``messages``; reactions with
    # ``message_reactions``.
    params = {
        "subscribed_fields": "messages,messaging_postbacks,message_reactions",
        "access_token": access_token,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{_ig_base()}/{instagram_id}/subscribed_apps", params=params)
    except (httpx.RequestError, httpx.TimeoutException) as exc:
        # Class name only — never str(exc) — so a token can't leak.
        return False, type(exc).__name__
    if resp.status_code >= 400:
        _code, message = _extract_error(resp)
        return False, message
    try:
        ok = bool(resp.json().get("success"))
    except ValueError:
        ok = False
    return (True, None) if ok else (False, "subscribe did not return success")


__all__ = [
    "FACEBOOK_LOGIN_SCOPES",
    "FACEBOOK_PAGE_SCOPES",
    "INSTAGRAM_LOGIN_SCOPES",
    "InstagramTokenResult",
    "OAuthTokenResult",
    "PageInfo",
    "PagesResult",
    "build_facebook_login_url",
    "build_instagram_login_url",
    "exchange_code_for_token",
    "exchange_for_long_lived",
    "exchange_instagram_code",
    "exchange_instagram_long_lived",
    "get_page_ig_account",
    "list_pages",
    "subscribe_instagram_messages",
    "subscribe_page_webhooks",
]
