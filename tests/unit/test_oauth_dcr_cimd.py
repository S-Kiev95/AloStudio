"""Unit tests for frictionless OAuth registration (RFC 7591, CIMD, RFC 8252 §7.3, CORS)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.domains.oauth.service import (
    OAuthError,
    _clean_dynamic_redirect_uris,
    authorization_server_metadata,
    is_cimd_client_id,
    parse_scope,
    protected_resource_metadata,
    redirect_uri_matches,
    register_dynamic_client,
    resolve_cimd_app,
)
from app.main import app


def test_metadata_advertises_dcr_cimd_and_scopes():
    meta = authorization_server_metadata()
    assert meta["registration_endpoint"].endswith("/oauth/register")
    assert meta["client_id_metadata_document_supported"] is True
    assert {"read", "operate", "admin_write", "write"} <= set(meta["scopes_supported"])

    prm = protected_resource_metadata()
    assert {"read", "operate", "admin_write", "write"} <= set(prm["scopes_supported"])


def test_parse_scope_supports_operate_admin_write_and_legacy_write():
    assert parse_scope(None) == "read"
    assert parse_scope("") == "read"
    assert parse_scope("read") == "read"
    assert parse_scope("operate") == "operate"
    assert parse_scope("read inbox_write") == "operate"
    assert parse_scope("read admin_write") == "admin_write"
    assert parse_scope("write") == "write"
    assert parse_scope("admin") is None
    assert parse_scope("read unknown") is None


def test_loopback_dynamic_port_matching_rfc8252():
    registered = ["http://127.0.0.1/callback", "http://localhost/oauth/cb"]
    assert redirect_uri_matches("http://127.0.0.1:54321/callback", registered) is True
    assert redirect_uri_matches("http://127.0.0.1:8080/callback", registered) is True
    assert redirect_uri_matches("http://localhost:39102/oauth/cb", registered) is True
    # Wrong path, wrong scheme, wrong host or fragment must fail.
    assert redirect_uri_matches("http://127.0.0.1:54321/other", registered) is False
    assert redirect_uri_matches("https://127.0.0.1:54321/callback", registered) is False
    assert redirect_uri_matches("http://evil.com:54321/callback", registered) is False
    assert redirect_uri_matches("http://127.0.0.1:54321/callback#frag", registered) is False
    assert redirect_uri_matches("http://127.0.0.1:99999/callback", registered) is False

    # Fixed-port non-zero loopback registration requires exact port.
    pinned = ["http://127.0.0.1:3000/callback"]
    assert redirect_uri_matches("http://127.0.0.1:3000/callback", pinned) is True
    assert redirect_uri_matches("http://127.0.0.1:4000/callback", pinned) is False


def test_dynamic_redirect_uris_allow_loopback_and_known_connectors_only():
    uris = _clean_dynamic_redirect_uris(
        [
            "http://127.0.0.1:51234/callback",
            "http://localhost/callback",
            "https://claude.ai/api/mcp/auth_callback",
            "https://chatgpt.com/connector_platform_oauth_redirect",
            "https://grok.com/connectors-oauth-exchange-code/",
        ]
    )
    assert len(uris) == 5

    with pytest.raises(OAuthError) as exc:
        _clean_dynamic_redirect_uris(["https://phishing.example.com/callback"])
    assert exc.value.error == "invalid_redirect_uri"

    # Only the exact callbacks: other pages of a trusted domain may redirect
    # anywhere (google.com/url?q=…) and would carry the code away.
    for uri in (
        "https://www.google.com/url?q=https://evil.example",
        "https://claude.ai/some/other/page",
        "https://gist.github.com/evil/callback",
        "https://evil.claude.ai/api/mcp/auth_callback",
        "https://grok.com/connectors-oauth-exchange-code/?next=https://evil.example",
    ):
        with pytest.raises(OAuthError):
            _clean_dynamic_redirect_uris([uri])

    # A CIMD document may return to its own host, and only that host.
    assert _clean_dynamic_redirect_uris(
        ["https://tool.example/cb"], extra_https_hosts=("tool.example",)
    ) == ["https://tool.example/cb"]
    with pytest.raises(OAuthError):
        _clean_dynamic_redirect_uris(
            ["https://sub.tool.example/cb"], extra_https_hosts=("tool.example",)
        )

    with pytest.raises(OAuthError):
        _clean_dynamic_redirect_uris(["http://127.0.0.1/callback#frag"])


@pytest.mark.asyncio
async def test_register_dynamic_client_enforces_public_pkce_only():
    session = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()

    with pytest.raises(OAuthError) as exc:
        await register_dynamic_client(
            session,
            {
                "client_name": "Confidential attempt",
                "redirect_uris": ["http://127.0.0.1/callback"],
                "token_endpoint_auth_method": "client_secret_basic",
            },
        )
    assert exc.value.error == "invalid_client_metadata"

    body = await register_dynamic_client(
        session,
        {
            "client_name": "  Claude   Code ",
            "redirect_uris": ["http://127.0.0.1/callback"],
        },
    )
    assert body["client_id"].startswith("alo_app_")
    assert body["client_name"] == "Claude Code"
    assert body["token_endpoint_auth_method"] == "none"
    assert "client_secret" not in body


def test_is_cimd_client_id_validation():
    assert is_cimd_client_id("https://claude.ai/oauth/client-metadata.json") is True
    assert is_cimd_client_id("https://claude.ai/") is False
    assert is_cimd_client_id("https://claude.ai") is False
    assert is_cimd_client_id("http://claude.ai/oauth/client.json") is False
    assert is_cimd_client_id("alo_app_123456") is False
    assert is_cimd_client_id("https://user:pass@claude.ai/client.json") is False


@pytest.mark.asyncio
async def test_resolve_cimd_app_validates_document_and_caches():
    session = MagicMock()
    exec_result = MagicMock()
    exec_result.first.return_value = None
    session.exec = AsyncMock(return_value=exec_result)
    session.flush = AsyncMock()
    session.refresh = AsyncMock()

    cimd_url = "https://connector.example.org/oauth/client.json"
    valid_doc = {
        "client_id": cimd_url,
        "client_name": "Example Connector",
        "redirect_uris": ["https://connector.example.org/cb", "http://127.0.0.1/cb"],
        "token_endpoint_auth_method": "none",
    }

    mock_http = AsyncMock()
    mock_http.__aenter__.return_value = mock_http
    mock_http.get.return_value = httpx.Response(200, json=valid_doc)

    with patch("app.domains.oauth.service.guarded_client", return_value=mock_http):
        resolved = await resolve_cimd_app(session, cimd_url)
    assert resolved is not None
    assert resolved.client_id == cimd_url
    assert resolved.name == "Example Connector"
    assert resolved.account_id is None

    # ChatGPT's: signed requests preferred, a public client possible.
    signed = {**valid_doc, "token_endpoint_auth_method": "private_key_jwt"}
    for doc, accepted in (
        ({**signed, "token_endpoint_auth_methods_supported": ["none", "private_key_jwt"]}, True),
        ({**signed, "token_endpoint_auth_methods_supported": ["private_key_jwt"]}, False),
        (signed, False),
    ):
        mock_http.get.return_value = httpx.Response(200, json=doc)
        with patch("app.domains.oauth.service.guarded_client", return_value=mock_http):
            assert (await resolve_cimd_app(session, cimd_url) is not None) is accepted

    # Mismatched client_id inside document is rejected.
    mock_http.get.return_value = httpx.Response(
        200, json={**valid_doc, "client_id": "https://other.example.org/oauth/client.json"}
    )
    with patch("app.domains.oauth.service.guarded_client", return_value=mock_http):
        assert await resolve_cimd_app(session, cimd_url) is None


@pytest.mark.asyncio
async def test_cors_on_discovery_and_mcp_preflight():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.get("/.well-known/oauth-authorization-server")
        assert r.status_code == 200
        assert r.headers["access-control-allow-origin"] == "*"

        opt_oauth = await ac.options("/oauth/register")
        assert opt_oauth.status_code == 204
        assert opt_oauth.headers["access-control-allow-origin"] == "*"

        opt_mcp = await ac.options("/mcp")
        assert opt_mcp.status_code == 204
        assert opt_mcp.headers["access-control-allow-origin"] == "*"
        assert "WWW-Authenticate" in opt_mcp.headers["access-control-expose-headers"]
