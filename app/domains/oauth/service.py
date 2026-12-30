"""OAuth 2.0 authorization server: registered apps, the user's consent and
the tokens.

Authorization code grant with PKCE (S256, required for public apps;
RFC 6749, RFC 7636) and rotating refresh tokens, token revocation
(RFC 7009) and the discovery documents (RFC 8414, RFC 9728). An access
token works on the MCP server (``app.mcp.service.resolve_token``) with the
scope the user granted, capped by their role in the account at the time of
use: a demoted administrator's tokens stop writing right away.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from sqlalchemy import update
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.core.outbound import guarded_client
from app.domains.accounts.models import Account
from app.domains.oauth.models import (
    OAUTH_SCOPE_ADMIN_WRITE,
    OAUTH_SCOPE_OPERATE,
    OAUTH_SCOPE_READ,
    OAUTH_SCOPE_WRITE,
    OAuthApplication,
    OAuthAuthorizationCode,
    OAuthToken,
)
from app.domains.users.models import ACCOUNT_USER_ROLE_ADMINISTRATOR, AccountUser, User
from app.mcp.scopes import account_allows_operators

CLIENT_ID_PREFIX = "alo_app_"
CLIENT_SECRET_PREFIX = "alo_secret_"
CODE_PREFIX = "alo_code_"
ACCESS_TOKEN_PREFIX = "alo_at_"
REFRESH_TOKEN_PREFIX = "alo_rt_"

CODE_TTL = timedelta(minutes=10)
ACCESS_TOKEN_TTL = timedelta(hours=1)
REFRESH_TOKEN_TTL = timedelta(days=30)
CIMD_CACHE_TTL = timedelta(hours=1)
CIMD_MAX_BYTES = 65_536
NAME_MAX_LENGTH = 80
MAX_REDIRECT_URIS = 10
_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
# The exact HTTPS callbacks of the connectors AloStudio documents. Desktop
# clients (Claude Code, VS Code, Antigravity) return to loopback instead.
ALLOWED_DYNAMIC_HTTPS_REDIRECTS: frozenset[str] = frozenset(
    {
        "https://claude.ai/api/mcp/auth_callback",
        "https://claude.com/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
        # xAI doesn't document it: it is the one grok.com/connectors registers.
        "https://grok.com/connectors-oauth-exchange-code/",
        "https://vscode.dev/redirect",
        "https://insiders.vscode.dev/redirect",
    }
)
_SCOPE_RANK: dict[str, int] = {
    OAUTH_SCOPE_READ: 0,
    OAUTH_SCOPE_OPERATE: 1,
    OAUTH_SCOPE_ADMIN_WRITE: 2,
    OAUTH_SCOPE_WRITE: 2,
}


class OAuthError(Exception):
    """An error of the OAuth protocol endpoints, answered as
    ``{"error", "error_description"}`` (RFC 6749 §5.2)."""

    def __init__(self, error: str, description: str, *, status_code: int = 400) -> None:
        super().__init__(description)
        self.error = error
        self.description = description
        self.status_code = status_code


class RedirectWithError(Exception):
    """An authorization request that is wrong but whose redirect URI is
    valid: the error goes back to the app, not to the user."""

    def __init__(self, redirect_to: str) -> None:
        super().__init__(redirect_to)
        self.redirect_to = redirect_to


@dataclass(slots=True)
class AuthorizeRequest:
    """A validated authorization request."""

    app: OAuthApplication
    redirect_uri: str
    scope: str
    state: str | None
    code_challenge: str | None


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _new_secret(prefix: str) -> str:
    return f"{prefix}{secrets.token_urlsafe(32)}"


def _now() -> datetime:
    return datetime.now(UTC)


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def issuer() -> str:
    """The public base URL: the consent page and every OAuth endpoint hang
    from it (the reverse proxy sends ``/oauth/authorize`` to the panel and
    the rest to the API)."""
    return get_settings().app_base_url.rstrip("/")


def endpoints() -> dict[str, str]:
    base = issuer()
    return {
        "authorization": f"{base}/oauth/authorize",
        "token": f"{base}/oauth/token",
        "revocation": f"{base}/oauth/revoke",
        "metadata": f"{base}/.well-known/oauth-authorization-server",
        "mcp": f"{base}/mcp",
    }


def authorization_server_metadata() -> dict[str, Any]:
    """RFC 8414 + RFC 7591 + CIMD."""
    urls = endpoints()
    base = issuer()
    client_auth = ["client_secret_basic", "client_secret_post", "none"]
    return {
        "issuer": base,
        "authorization_endpoint": urls["authorization"],
        "token_endpoint": urls["token"],
        "revocation_endpoint": urls["revocation"],
        "registration_endpoint": f"{base}/oauth/register",
        "client_id_metadata_document_supported": True,
        "scopes_supported": [
            OAUTH_SCOPE_READ,
            OAUTH_SCOPE_OPERATE,
            OAUTH_SCOPE_ADMIN_WRITE,
            OAUTH_SCOPE_WRITE,
        ],
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": client_auth,
        "revocation_endpoint_auth_methods_supported": client_auth,
    }


def protected_resource_metadata() -> dict[str, Any]:
    """RFC 9728: tells an MCP client which server issues tokens for /mcp."""
    return {
        "resource": endpoints()["mcp"],
        "authorization_servers": [issuer()],
        "scopes_supported": [
            OAUTH_SCOPE_READ,
            OAUTH_SCOPE_OPERATE,
            OAUTH_SCOPE_ADMIN_WRITE,
            OAUTH_SCOPE_WRITE,
        ],
        "bearer_methods_supported": ["header"],
    }


def protected_resource_metadata_url() -> str:
    return f"{issuer()}/.well-known/oauth-protected-resource/mcp"


def scope_rank(scope: str) -> int:
    return _SCOPE_RANK.get(scope, -1)


def parse_scope(raw: str | None) -> str | None:
    """Normalize requested OAuth scopes; returns ``None`` for unknown scopes."""
    words = set((raw or "").split())
    allowed = {
        OAUTH_SCOPE_READ,
        OAUTH_SCOPE_OPERATE,
        "inbox_write",
        OAUTH_SCOPE_ADMIN_WRITE,
        OAUTH_SCOPE_WRITE,
    }
    if not words <= allowed:
        return None
    if OAUTH_SCOPE_WRITE in words:
        return OAUTH_SCOPE_WRITE
    if OAUTH_SCOPE_ADMIN_WRITE in words:
        return OAUTH_SCOPE_ADMIN_WRITE
    if OAUTH_SCOPE_OPERATE in words or "inbox_write" in words:
        return OAUTH_SCOPE_OPERATE
    return OAUTH_SCOPE_READ


def scope_allowed(scope: str, role: int, *, allow_operators: bool = True) -> bool:
    """Whether ``role`` may grant or hold ``scope`` on an account."""
    if role == ACCOUNT_USER_ROLE_ADMINISTRATOR:
        return scope in _SCOPE_RANK
    if not allow_operators:
        return False
    return scope in {OAUTH_SCOPE_READ, OAUTH_SCOPE_OPERATE}


def with_params(uri: str, **params: str | None) -> str:
    """``uri`` with ``params`` added to its query string (``None`` skipped)."""
    parts = urlsplit(uri)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query += [(k, v) for k, v in params.items() if v is not None]
    return urlunsplit(parts._replace(query=urlencode(query)))


# ---------------------------------------------------------------------------
# Apps (an account's registered clients)
# ---------------------------------------------------------------------------
def _clean_name(raw: str) -> str:
    name = " ".join(raw.split())
    if not 1 <= len(name) <= NAME_MAX_LENGTH:
        raise _unprocessable(f"El nombre tiene que tener entre 1 y {NAME_MAX_LENGTH} caracteres.")
    return name


def _clean_redirect_uris(raw: list[str]) -> list[str]:
    uris = list(dict.fromkeys(u.strip() for u in raw if u.strip()))
    if not 1 <= len(uris) <= MAX_REDIRECT_URIS:
        raise _unprocessable(f"Cargá entre 1 y {MAX_REDIRECT_URIS} URL de retorno.")
    for uri in uris:
        parts = urlsplit(uri)
        if "#" in uri:
            raise _unprocessable(f"{uri}: una URL de retorno no puede tener #.")
        secure = parts.scheme == "https" and bool(parts.hostname)
        loopback = parts.scheme == "http" and parts.hostname in _LOOPBACK_HOSTS
        if not (secure or loopback):
            raise _unprocessable(
                f"{uri}: tiene que empezar con https:// (o http://localhost para desarrollo)."
            )
    return uris


async def list_apps(session: AsyncSession, *, account_id: int) -> list[OAuthApplication]:
    return list(
        (
            await session.exec(
                select(OAuthApplication)
                .where(OAuthApplication.account_id == account_id)
                .order_by(OAuthApplication.id)  # type: ignore[arg-type]
            )
        ).all()
    )


async def get_app(
    session: AsyncSession, *, account_id: int, app_id: int
) -> OAuthApplication:
    app = (
        await session.exec(
            select(OAuthApplication).where(
                OAuthApplication.id == app_id,
                OAuthApplication.account_id == account_id,
            )
        )
    ).first()
    if app is None:
        raise ChatwootHTTPException(
            status_code=404, detail={"message": "No se encontró la app."}
        )
    return app


async def authorization_counts(session: AsyncSession, app_ids: list[int]) -> dict[int, int]:
    """How many (user, account) pairs hold a live grant of each app."""
    if not app_ids:
        return {}
    rows = (
        await session.exec(
            select(OAuthToken.application_id, OAuthToken.account_id, OAuthToken.user_id)
            .where(
                OAuthToken.application_id.in_(app_ids),  # type: ignore[attr-defined]
                OAuthToken.revoked_at.is_(None),  # type: ignore[union-attr]
                OAuthToken.refresh_expires_at > _now(),  # type: ignore[operator]
            )
            .distinct()
        )
    ).all()
    counts: dict[int, int] = {}
    for application_id, _account_id, _user_id in rows:
        counts[application_id] = counts.get(application_id, 0) + 1
    return counts


async def create_app(
    session: AsyncSession,
    *,
    account_id: int,
    created_by_id: int | None,
    name: str,
    redirect_uris: list[str],
    confidential: bool,
) -> tuple[OAuthApplication, str | None]:
    """The new app and its secret (``None`` for a public app). The secret
    is not stored: this is the only time anyone sees it."""
    secret = _new_secret(CLIENT_SECRET_PREFIX) if confidential else None
    app = OAuthApplication(
        account_id=account_id,
        created_by_id=created_by_id,
        name=_clean_name(name),
        client_id=f"{CLIENT_ID_PREFIX}{secrets.token_hex(12)}",
        client_secret_hash=_hash(secret) if secret else None,
        redirect_uris=_clean_redirect_uris(redirect_uris),
    )
    session.add(app)
    await session.flush()
    await session.refresh(app)
    return app, secret


async def update_app(
    session: AsyncSession,
    app: OAuthApplication,
    *,
    name: str | None,
    redirect_uris: list[str] | None,
) -> OAuthApplication:
    if name is not None:
        app.name = _clean_name(name)
    if redirect_uris is not None:
        app.redirect_uris = _clean_redirect_uris(redirect_uris)
    session.add(app)
    await session.flush()
    await session.refresh(app)
    return app


async def rotate_secret(session: AsyncSession, app: OAuthApplication) -> str:
    if app.client_secret_hash is None:
        raise _unprocessable("Una app pública no tiene secreto: usa PKCE.")
    secret = _new_secret(CLIENT_SECRET_PREFIX)
    app.client_secret_hash = _hash(secret)
    session.add(app)
    await session.flush()
    await session.refresh(app)
    return secret


async def delete_app(session: AsyncSession, app: OAuthApplication) -> None:
    """Its codes and tokens go with it (ON DELETE CASCADE)."""
    await session.delete(app)
    await session.flush()


# ---------------------------------------------------------------------------
# Approved apps (a user's live grants in an account)
# ---------------------------------------------------------------------------
async def live_grants(
    session: AsyncSession, *, account_id: int, user_id: int
) -> list[tuple[OAuthApplication, list[OAuthToken]]]:
    tokens = (
        await session.exec(
            select(OAuthToken)
            .where(
                OAuthToken.account_id == account_id,
                OAuthToken.user_id == user_id,
                OAuthToken.revoked_at.is_(None),  # type: ignore[union-attr]
                OAuthToken.refresh_expires_at > _now(),  # type: ignore[operator]
            )
            .order_by(OAuthToken.id)  # type: ignore[arg-type]
        )
    ).all()
    by_app: dict[int, list[OAuthToken]] = {}
    for token in tokens:
        by_app.setdefault(token.application_id, []).append(token)
    if not by_app:
        return []
    apps = (
        await session.exec(
            select(OAuthApplication).where(OAuthApplication.id.in_(list(by_app)))  # type: ignore[union-attr]
        )
    ).all()
    return [(app, by_app[app.id]) for app in sorted(apps, key=lambda a: a.id)]  # type: ignore[index, arg-type, return-value]


async def revoke_grant(
    session: AsyncSession, *, application_id: int, account_id: int, user_id: int
) -> int:
    """Revoke every live token of the app for this user in this account.
    Returns how many were revoked."""
    result = await session.exec(  # type: ignore[call-overload]
        update(OAuthToken)
        .where(
            OAuthToken.application_id == application_id,  # type: ignore[arg-type]
            OAuthToken.account_id == account_id,  # type: ignore[arg-type]
            OAuthToken.user_id == user_id,  # type: ignore[arg-type]
            OAuthToken.revoked_at.is_(None),  # type: ignore[union-attr]
        )
        .values(revoked_at=_now())
    )
    return result.rowcount


# ---------------------------------------------------------------------------
# Dynamic Client Registration (RFC 7591), CIMD & RFC 8252 loopback ports
# ---------------------------------------------------------------------------
def _valid_port(parts: Any) -> int | None:
    try:
        port = parts.port
    except ValueError as exc:
        raise OAuthError("invalid_redirect_uri", "Puerto inválido en redirect_uri.") from exc
    if port is not None and not (1 <= port <= 65535):
        raise OAuthError("invalid_redirect_uri", "Puerto inválido en redirect_uri.")
    return port


def _clean_dynamic_redirect_uris(
    raw: Any,
    *,
    extra_https_hosts: tuple[str, ...] = (),
) -> list[str]:
    if not isinstance(raw, list) or not (1 <= len(raw) <= MAX_REDIRECT_URIS):
        raise OAuthError(
            "invalid_redirect_uri",
            f"redirect_uris debe incluir entre 1 y {MAX_REDIRECT_URIS} URLs.",
        )
    uris: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip() or "#" in item:
            raise OAuthError("invalid_redirect_uri", "URL de retorno mal formada.")
        uri = item.strip()
        parts = urlsplit(uri)
        _valid_port(parts)
        host = (parts.hostname or "").lower()
        is_loopback = parts.scheme == "http" and host in _LOOPBACK_HOSTS
        # Exact callbacks only: a whole domain such as google.com has open
        # redirects, so an app anyone registers under a trusted name could
        # carry the code off (review of 2026-11-29). A CIMD document may
        # also return to its own host, which the consent screen shows.
        is_allowed_https = parts.scheme == "https" and (
            uri in ALLOWED_DYNAMIC_HTTPS_REDIRECTS
            or (bool(host) and host in extra_https_hosts)
        )
        if not (is_loopback or is_allowed_https):
            raise OAuthError(
                "invalid_redirect_uri",
                f"{uri}: el registro automático solo admite loopback local o conectores HTTPS reconocidos.",
            )
        if uri not in uris:
            uris.append(uri)
    return uris


def redirect_uri_matches(requested: str, registered_uris: list[str]) -> bool:
    """RFC 6749 exact match, plus RFC 8252 §7.3 dynamic port matching on
    loopback HTTP URIs when a registered loopback URI omits the port (or
    uses port 0)."""
    if requested in registered_uris:
        return True
    if "#" in requested:
        return False
    req = urlsplit(requested)
    try:
        req_port = req.port
    except ValueError:
        return False
    if req.scheme != "http" or (req.hostname or "").lower() not in _LOOPBACK_HOSTS:
        return False
    if req_port is not None and not (1 <= req_port <= 65535):
        return False
    req_host = (req.hostname or "").lower()
    req_path = req.path or "/"
    for reg_raw in registered_uris:
        reg = urlsplit(reg_raw)
        try:
            reg_port = reg.port
        except ValueError:
            continue
        if (
            reg.scheme == "http"
            and (reg.hostname or "").lower() == req_host
            and (reg.path or "/") == req_path
            and reg.query == req.query
            and reg_port in (None, 0)
        ):
            return True
    return False


async def register_dynamic_client(
    session: AsyncSession, payload: dict[str, Any]
) -> dict[str, Any]:
    """RFC 7591 public PKCE client registration."""
    auth_method = payload.get("token_endpoint_auth_method") or "none"
    if auth_method != "none":
        raise OAuthError(
            "invalid_client_metadata",
            "Solo se admite registro dinámico de clientes públicos con PKCE (token_endpoint_auth_method=none).",
        )
    grant_types = payload.get("grant_types") or ["authorization_code", "refresh_token"]
    if (
        not isinstance(grant_types, list)
        or "authorization_code" not in grant_types
        or not set(grant_types) <= {"authorization_code", "refresh_token"}
    ):
        raise OAuthError(
            "invalid_client_metadata",
            "grant_types solo admite authorization_code y refresh_token.",
        )
    response_types = payload.get("response_types") or ["code"]
    if response_types != ["code"]:
        raise OAuthError(
            "invalid_client_metadata",
            "response_types debe ser ['code'].",
        )
    raw_name = payload.get("client_name")
    name = " ".join(str(raw_name).split())[:NAME_MAX_LENGTH] if raw_name else "Asistente MCP"
    if not name:
        name = "Asistente MCP"
    uris = _clean_dynamic_redirect_uris(payload.get("redirect_uris"))
    now = _now()
    app = OAuthApplication(
        account_id=None,
        created_by_id=None,
        name=name,
        client_id=f"{CLIENT_ID_PREFIX}{secrets.token_hex(12)}",
        client_secret_hash=None,
        redirect_uris=uris,
    )
    session.add(app)
    await session.flush()
    await session.refresh(app)
    return {
        "client_id": app.client_id,
        "client_id_issued_at": int(now.timestamp()),
        "client_name": app.name,
        "redirect_uris": app.redirect_uris,
        "grant_types": list(dict.fromkeys(grant_types)),
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }


def is_cimd_client_id(client_id: str | None) -> bool:
    """Whether ``client_id`` is a Client ID Metadata Document HTTPS URL."""
    if not client_id or len(client_id) > 2048 or "#" in client_id:
        return False
    parts = urlsplit(client_id)
    return (
        parts.scheme == "https"
        and bool(parts.hostname)
        and parts.path not in ("", "/")
        and parts.username is None
        and parts.password is None
    )


async def resolve_cimd_app(session: AsyncSession, client_id: str) -> OAuthApplication | None:
    """Fetch, validate and cache a CIMD client metadata document."""
    existing = await app_by_client_id(session, client_id)
    now = _now()
    if (
        existing is not None
        and existing.updated_at is not None
        and (now - existing.updated_at) < CIMD_CACHE_TTL
    ):
        return existing

    parts = urlsplit(client_id)
    assert parts.hostname is not None
    try:
        async with guarded_client(timeout=5.0, follow_redirects=False) as http:
            resp = await http.get(client_id, headers={"Accept": "application/json"})
    except httpx.HTTPError:
        return None
    if resp.status_code != 200 or len(resp.content) > CIMD_MAX_BYTES:
        return None
    try:
        doc = json.loads(resp.content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict) or doc.get("client_id") != client_id:
        return None
    # ChatGPT prefers signed requests and lists every method it can use: a
    # public client with PKCE ("none") among them, which is what we take.
    methods = doc.get("token_endpoint_auth_methods_supported")
    if not isinstance(methods, list):
        methods = [doc.get("token_endpoint_auth_method") or "none"]
    if "none" not in methods:
        return None
    try:
        uris = _clean_dynamic_redirect_uris(
            doc.get("redirect_uris"),
            extra_https_hosts=(parts.hostname.lower(),),
        )
    except OAuthError:
        return None
    raw_name = doc.get("client_name")
    name = (
        " ".join(str(raw_name).split())[:NAME_MAX_LENGTH]
        if raw_name
        else parts.hostname[:NAME_MAX_LENGTH]
    ) or parts.hostname[:NAME_MAX_LENGTH]

    if existing is None:
        existing = OAuthApplication(
            account_id=None,
            created_by_id=None,
            name=name,
            client_id=client_id,
            client_secret_hash=None,
            redirect_uris=uris,
        )
    else:
        existing.name = name
        existing.redirect_uris = uris
        existing.updated_at = now
    session.add(existing)
    await session.flush()
    await session.refresh(existing)
    return existing


# ---------------------------------------------------------------------------
# Consent
# ---------------------------------------------------------------------------
async def app_by_client_id(session: AsyncSession, client_id: str | None) -> OAuthApplication | None:
    if not client_id:
        return None
    return (
        await session.exec(select(OAuthApplication).where(OAuthApplication.client_id == client_id))
    ).first()


async def resolve_or_get_app(
    session: AsyncSession, client_id: str | None
) -> OAuthApplication | None:
    if not client_id:
        return None
    if is_cimd_client_id(client_id):
        return await resolve_cimd_app(session, client_id)
    return await app_by_client_id(session, client_id)


async def validate_authorize(
    session: AsyncSession, params: dict[str, Any]
) -> AuthorizeRequest:
    """Check an authorization request. A bad app or redirect URI is told to
    the user (never redirect to an unregistered URI); anything else goes back
    to the app as :class:`RedirectWithError`."""
    app = await resolve_or_get_app(session, params.get("client_id"))
    if app is None:
        raise ChatwootHTTPException(
            status_code=400, detail={"message": "La app que pide acceso no existe."}
        )
    redirect_uri = params.get("redirect_uri")
    if not redirect_uri:
        if len(app.redirect_uris) != 1:
            raise ChatwootHTTPException(
                status_code=400, detail={"message": "Falta la URL de retorno de la app."}
            )
        redirect_uri = app.redirect_uris[0]
    elif not redirect_uri_matches(redirect_uri, app.redirect_uris):
        raise ChatwootHTTPException(
            status_code=400,
            detail={"message": "La URL de retorno no está registrada para esta app."},
        )
    state = params.get("state")

    def back(error: str, description: str) -> RedirectWithError:
        return RedirectWithError(
            with_params(redirect_uri, error=error, error_description=description, state=state)
        )

    if params.get("response_type") != "code":
        raise back("unsupported_response_type", "Solo se acepta response_type=code.")
    scope = parse_scope(params.get("scope"))
    if scope is None:
        raise back(
            "invalid_scope",
            "Los permisos posibles son read, operate y admin_write.",
        )
    challenge = params.get("code_challenge")
    if challenge:
        if params.get("code_challenge_method") != "S256":
            raise back("invalid_request", "Solo se acepta code_challenge_method=S256.")
        if not 43 <= len(challenge) <= 128:
            raise back("invalid_request", "code_challenge no es válido.")
    elif app.client_secret_hash is None:
        raise back("invalid_request", "Una app pública tiene que usar PKCE (code_challenge).")
    return AuthorizeRequest(
        app=app,
        redirect_uri=redirect_uri,
        scope=scope,
        state=state,
        code_challenge=challenge or None,
    )


async def memberships(
    session: AsyncSession, *, user_id: int
) -> list[tuple[Account, AccountUser]]:
    rows = (
        await session.exec(
            select(Account, AccountUser)
            .join(AccountUser, AccountUser.account_id == Account.id)  # type: ignore[arg-type]
            .where(AccountUser.user_id == user_id)
            .order_by(Account.id)  # type: ignore[arg-type]
        )
    ).all()
    return list(rows)  # type: ignore[arg-type]


async def _membership(session: AsyncSession, *, account_id: int, user_id: int) -> AccountUser | None:
    return (
        await session.exec(
            select(AccountUser).where(
                AccountUser.account_id == account_id,
                AccountUser.user_id == user_id,
            )
        )
    ).first()


def denied_redirect(request: AuthorizeRequest) -> str:
    return with_params(request.redirect_uri, error="access_denied", state=request.state)


async def approve(
    session: AsyncSession, user: User, request: AuthorizeRequest, *, account_id: int | None
) -> str:
    """The user said yes on ``account_id``: the redirect carrying the code."""
    membership = (
        await _membership(session, account_id=account_id, user_id=user.id)  # type: ignore[arg-type]
        if account_id is not None
        else None
    )
    account = await session.get(Account, account_id) if account_id is not None else None
    if membership is None or account is None:
        raise ChatwootHTTPException(
            status_code=403, detail={"message": "Elegí una de tus cuentas."}
        )
    allow_ops = account_allows_operators(account)
    if not scope_allowed(request.scope, membership.role, allow_operators=allow_ops):
        msg = (
            "Los asistentes externos están desactivados para operadores en esta cuenta."
            if not allow_ops
            else "Tu rol en esa cuenta solo permite permisos de lectura u operación de bandeja."
        )
        raise ChatwootHTTPException(status_code=403, detail={"message": msg})
    code = _new_secret(CODE_PREFIX)
    session.add(
        OAuthAuthorizationCode(
            application_id=request.app.id,  # type: ignore[arg-type]
            account_id=account_id,
            user_id=user.id,  # type: ignore[arg-type]
            code_hash=_hash(code),
            redirect_uri=request.redirect_uri,
            scope=request.scope,
            code_challenge=request.code_challenge,
            expires_at=_now() + CODE_TTL,
        )
    )
    await session.flush()
    return with_params(request.redirect_uri, code=code, state=request.state)


# ---------------------------------------------------------------------------
# Token endpoint
# ---------------------------------------------------------------------------
async def authenticate_client(
    session: AsyncSession, *, client_id: str | None, client_secret: str | None
) -> OAuthApplication:
    """A confidential app proves itself with its secret; a public one only
    names itself (PKCE protects its codes)."""
    app = await resolve_or_get_app(session, client_id)
    if app is None:
        raise OAuthError("invalid_client", "Cliente desconocido.", status_code=401)
    if app.client_secret_hash is None:
        if client_secret:
            raise OAuthError("invalid_client", "Esta app es pública: no tiene secreto.", status_code=401)
        return app
    if not client_secret or not hmac.compare_digest(_hash(client_secret), app.client_secret_hash):
        raise OAuthError("invalid_client", "El secreto de la app no es válido.", status_code=401)
    return app


def _pkce_matches(verifier: str, challenge: str) -> bool:
    digest = hashlib.sha256(verifier.encode("ascii", errors="ignore")).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(expected, challenge)


async def _issue(
    session: AsyncSession, *, application_id: int, account_id: int, user_id: int, scope: str
) -> dict[str, Any]:
    access = _new_secret(ACCESS_TOKEN_PREFIX)
    refresh = _new_secret(REFRESH_TOKEN_PREFIX)
    now = _now()
    session.add(
        OAuthToken(
            application_id=application_id,
            account_id=account_id,
            user_id=user_id,
            scope=scope,
            access_token_hash=_hash(access),
            access_expires_at=now + ACCESS_TOKEN_TTL,
            refresh_token_hash=_hash(refresh),
            refresh_expires_at=now + REFRESH_TOKEN_TTL,
        )
    )
    await session.flush()
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": int(ACCESS_TOKEN_TTL.total_seconds()),
        "refresh_token": refresh,
        "scope": scope,
    }


async def exchange_code(
    session: AsyncSession,
    app: OAuthApplication,
    *,
    code: str | None,
    redirect_uri: str | None,
    code_verifier: str | None,
) -> dict[str, Any]:
    row = (
        await session.exec(
            select(OAuthAuthorizationCode).where(
                OAuthAuthorizationCode.code_hash == _hash(code or ""),
                OAuthAuthorizationCode.application_id == app.id,
            )
        )
    ).first()
    if row is None:
        raise OAuthError("invalid_grant", "El código no es válido.")
    if row.used_at is not None:
        # A code used twice means it leaked: what it bought is cut off too.
        await revoke_grant(
            session, application_id=app.id, account_id=row.account_id, user_id=row.user_id  # type: ignore[arg-type]
        )
        raise OAuthError("invalid_grant", "El código ya se usó.")
    if row.expires_at <= _now():
        raise OAuthError("invalid_grant", "El código venció.")
    if (redirect_uri or row.redirect_uri) != row.redirect_uri:
        raise OAuthError("invalid_grant", "La URL de retorno no coincide con la de la autorización.")
    if row.code_challenge is not None:
        if not code_verifier or not _pkce_matches(code_verifier, row.code_challenge):
            raise OAuthError("invalid_grant", "code_verifier no coincide con el code_challenge.")
    # Single use even against two simultaneous requests.
    claimed = await session.exec(  # type: ignore[call-overload]
        update(OAuthAuthorizationCode)
        .where(
            OAuthAuthorizationCode.id == row.id,  # type: ignore[arg-type]
            OAuthAuthorizationCode.used_at.is_(None),  # type: ignore[union-attr]
        )
        .values(used_at=_now())
    )
    if claimed.rowcount != 1:
        raise OAuthError("invalid_grant", "El código ya se usó.")
    if await _membership(session, account_id=row.account_id, user_id=row.user_id) is None:
        raise OAuthError("invalid_grant", "El usuario ya no es parte de la cuenta.")
    return await _issue(
        session,
        application_id=app.id,  # type: ignore[arg-type]
        account_id=row.account_id,
        user_id=row.user_id,
        scope=row.scope,
    )


async def refresh(
    session: AsyncSession, app: OAuthApplication, *, refresh_token: str | None, scope: str | None
) -> dict[str, Any]:
    row = (
        await session.exec(
            select(OAuthToken).where(
                OAuthToken.refresh_token_hash == _hash(refresh_token or ""),
                OAuthToken.application_id == app.id,
            )
        )
    ).first()
    if row is None:
        raise OAuthError("invalid_grant", "El refresh token no es válido.")
    if row.revoked_at is not None:
        # A rotated refresh token came back: someone kept a copy.
        await revoke_grant(
            session, application_id=app.id, account_id=row.account_id, user_id=row.user_id  # type: ignore[arg-type]
        )
        raise OAuthError("invalid_grant", "El refresh token ya se usó o fue revocado.")
    if row.refresh_expires_at <= _now():
        raise OAuthError("invalid_grant", "El refresh token venció.")
    granted = row.scope
    if scope is not None:
        asked = parse_scope(scope)
        if asked is None or scope_rank(asked) > scope_rank(granted):
            raise OAuthError("invalid_scope", "No se pueden pedir más permisos que los autorizados.")
        granted = asked
    if await _membership(session, account_id=row.account_id, user_id=row.user_id) is None:
        raise OAuthError("invalid_grant", "El usuario ya no es parte de la cuenta.")
    rotated = await session.exec(  # type: ignore[call-overload]
        update(OAuthToken)
        .where(OAuthToken.id == row.id, OAuthToken.revoked_at.is_(None))  # type: ignore[arg-type, union-attr]
        .values(revoked_at=_now())
    )
    if rotated.rowcount != 1:
        raise OAuthError("invalid_grant", "El refresh token ya se usó o fue revocado.")
    return await _issue(
        session,
        application_id=app.id,  # type: ignore[arg-type]
        account_id=row.account_id,
        user_id=row.user_id,
        scope=granted,
    )


async def revoke_token(session: AsyncSession, app: OAuthApplication, *, token: str | None) -> None:
    """RFC 7009: revoke an access or refresh token of this app. An unknown
    token is not an error."""
    digest = _hash(token or "")
    await session.exec(  # type: ignore[call-overload]
        update(OAuthToken)
        .where(
            OAuthToken.application_id == app.id,  # type: ignore[arg-type]
            (OAuthToken.access_token_hash == digest) | (OAuthToken.refresh_token_hash == digest),  # type: ignore[arg-type, operator]
            OAuthToken.revoked_at.is_(None),  # type: ignore[union-attr]
        )
        .values(revoked_at=_now())
    )


# ---------------------------------------------------------------------------
# Using a token (MCP)
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class AccessGrant:
    account: Account
    user: User
    scope: str
    app_name: str = "OAuth"


async def resolve_access_token(session: AsyncSession, token: str) -> AccessGrant | None:
    """The account, user and effective scope behind a live access token, or
    ``None``. The scope is capped by the user's current role."""
    row = (
        await session.exec(
            select(OAuthToken).where(OAuthToken.access_token_hash == _hash(token))
        )
    ).first()
    now = _now()
    if row is None or row.revoked_at is not None or row.access_expires_at <= now:
        return None
    membership = await _membership(session, account_id=row.account_id, user_id=row.user_id)
    account = await session.get(Account, row.account_id)
    user = await session.get(User, row.user_id)
    app = await session.get(OAuthApplication, row.application_id)
    if membership is None or account is None or user is None:
        return None
    allow_ops = account_allows_operators(account)
    if membership.role != ACCOUNT_USER_ROLE_ADMINISTRATOR and not allow_ops:
        return None
    row.last_used_at = now
    session.add(row)
    if scope_allowed(row.scope, membership.role, allow_operators=allow_ops):
        effective = row.scope
    elif membership.role != ACCOUNT_USER_ROLE_ADMINISTRATOR and scope_rank(row.scope) > scope_rank(OAUTH_SCOPE_OPERATE):
        effective = OAUTH_SCOPE_OPERATE
    else:
        effective = OAUTH_SCOPE_READ
    return AccessGrant(
        account=account,
        user=user,
        scope=effective,
        app_name=app.name if app is not None else "OAuth",
    )


__all__ = [
    "ACCESS_TOKEN_PREFIX",
    "ALLOWED_DYNAMIC_HTTPS_REDIRECTS",
    "AccessGrant",
    "AuthorizeRequest",
    "OAuthError",
    "RedirectWithError",
    "app_by_client_id",
    "approve",
    "authenticate_client",
    "authorization_counts",
    "authorization_server_metadata",
    "create_app",
    "delete_app",
    "denied_redirect",
    "endpoints",
    "exchange_code",
    "get_app",
    "is_cimd_client_id",
    "issuer",
    "list_apps",
    "live_grants",
    "memberships",
    "parse_scope",
    "protected_resource_metadata",
    "protected_resource_metadata_url",
    "redirect_uri_matches",
    "refresh",
    "register_dynamic_client",
    "resolve_access_token",
    "resolve_cimd_app",
    "resolve_or_get_app",
    "revoke_grant",
    "revoke_token",
    "rotate_secret",
    "scope_allowed",
    "scope_rank",
    "update_app",
    "validate_authorize",
    "with_params",
]
