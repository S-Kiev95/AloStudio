"""S3 / MinIO pre-signed URL helper — dependency-free SigV4.

Chatwoot leans on ActiveStorage's direct-upload flow (the browser PUTs
straight to S3 with a pre-signed URL, then references the blob). We don't
ship ActiveStorage, and rather than pull in boto3/aioboto3 just for URL
signing we hand-roll the AWS Signature V4 *query-string* variant with the
standard library (``hmac`` + ``hashlib``). That's all a pre-signed URL is:
a deterministic HMAC chain over a canonical request.

The signed URL lets a client (the dashboard composer) upload an attachment
directly to the object store without the bytes ever transiting our API;
the resulting :func:`object_url` is what we persist as the attachment's
``external_url``.

Path-style addressing (``<endpoint>/<bucket>/<key>``) so it works against
MinIO out of the box; ``s3_*`` settings drive the credentials + region.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from urllib.parse import quote, urlparse

import httpx
from fastapi.responses import Response, StreamingResponse

from app.core.config import get_settings
from app.core.outbound import BlockedDestination, guarded_client

_SERVICE = "s3"
_ALGORITHM = "AWS4-HMAC-SHA256"
# Pre-signed uploads carry no signed body — S3 accepts UNSIGNED-PAYLOAD for
# the query-string auth variant.
_UNSIGNED_PAYLOAD = "UNSIGNED-PAYLOAD"
_READ_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret: str, date_stamp: str, region: str) -> bytes:
    k_date = _hmac(("AWS4" + secret).encode("utf-8"), date_stamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, _SERVICE)
    return _hmac(k_service, "aws4_request")


def _canonical_uri(bucket: str, key: str) -> str:
    """Path-style canonical URI: ``/<bucket>[/<key>]``.

    The key is URI-encoded but ``/`` is preserved so nested prefixes
    (``accounts/2/uploads/…``) stay intact. An empty key targets the
    bucket itself (used for bucket creation)."""
    uri = "/" + quote(bucket, safe="")
    if key:
        uri += "/" + quote(key, safe="/")
    return uri


def presigned_put_url(
    key: str,
    *,
    expires: int = 900,
    method: str = "PUT",
    now: datetime | None = None,
) -> str:
    """Return a pre-signed URL a client can use to ``method`` (default
    PUT) an object at ``key`` directly on the object store.

    ``expires`` is the validity window in seconds (default 15 min).
    ``now`` is injectable for deterministic tests.
    """
    settings = get_settings()
    parsed = urlparse(settings.s3_endpoint_url.rstrip("/"))
    host = parsed.netloc
    scheme = parsed.scheme
    region = settings.s3_region
    access_key = settings.s3_access_key
    secret_key = settings.s3_secret_key
    bucket = settings.s3_bucket

    now = now or datetime.now(UTC)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")

    canonical_uri = _canonical_uri(bucket, key)
    credential = f"{access_key}/{date_stamp}/{region}/{_SERVICE}/aws4_request"
    query_params = {
        "X-Amz-Algorithm": _ALGORITHM,
        "X-Amz-Credential": credential,
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(expires),
        "X-Amz-SignedHeaders": "host",
    }
    canonical_query = "&".join(
        f"{quote(k, safe='')}={quote(v, safe='')}"
        for k, v in sorted(query_params.items())
    )
    canonical_headers = f"host:{host}\n"
    signed_headers = "host"
    canonical_request = "\n".join(
        [
            method,
            canonical_uri,
            canonical_query,
            canonical_headers,
            signed_headers,
            _UNSIGNED_PAYLOAD,
        ]
    )

    scope = f"{date_stamp}/{region}/{_SERVICE}/aws4_request"
    string_to_sign = "\n".join(
        [
            _ALGORITHM,
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    signature = hmac.new(
        _signing_key(secret_key, date_stamp, region),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    return (
        f"{scheme}://{host}{canonical_uri}"
        f"?{canonical_query}&X-Amz-Signature={signature}"
    )


def object_url(key: str) -> str:
    """The stable object URL persisted as an attachment's ``external_url``.

    Not pre-signed — reading is governed by the bucket/object policy (for
    a private bucket the dashboard fetches a pre-signed GET the same way it
    uploads). We keep the raw path-style URL so the value round-trips
    regardless of how reads are gated in a given deployment.
    """
    settings = get_settings()
    endpoint = settings.s3_endpoint_url.rstrip("/")
    return f"{endpoint}{_canonical_uri(settings.s3_bucket, key)}"


def stored_key(stored_url: str) -> str | None:
    """The object key of a URL in our own bucket; ``None`` for any other URL."""
    from urllib.parse import unquote

    marker = object_url("") + "/"
    if not stored_url.startswith(marker):
        return None
    return unquote(stored_url[len(marker) :])


def url_version(stored_url: str) -> str:
    """Changes with the file: the ``?v=`` of a link that is otherwise always
    the same, so a browser doesn't keep showing the one before."""
    return hashlib.sha256(stored_url.encode("utf-8")).hexdigest()[:12]


def is_inside(key: str, folder: str) -> bool:
    return key.startswith(f"{folder}/") and ".." not in key.split("/")


def belongs_to(key: str, account_id: int) -> bool:
    """Whether ``key`` is a file of the account: all of them are kept under
    ``accounts/{account_id}/``."""
    return is_inside(key, f"accounts/{account_id}")


def signed_read_url(stored_url: str, *, account_id: int, expires: int = 3600) -> str:
    """Pre-sign a GET for a stored object URL so a *private* bucket's
    attachment still renders in the browser.

    URLs that don't point at our own bucket (external embeds, legacy direct
    links, or a non-configured store) pass through unchanged — so existing
    non-store ``external_url`` values are unaffected.

    The URL may be one that somebody typed, so a file that isn't the
    account's is refused: a :class:`BlockedDestination`, which callers take
    as a failed request.
    """
    key = stored_key(stored_url)
    if key is None:
        return stored_url
    if not belongs_to(key, account_id):
        raise BlockedDestination(
            "the file is not the account's", request=httpx.Request("GET", stored_url)
        )
    return presigned_put_url(key, method="GET", expires=expires)


# What the browser shows as it is: images, audio, video and its PDF viewer.
# Anything else (an HTML or SVG file a customer sent, say) is only a
# download, sandboxed: served from our own origin, it must never run as one
# of our pages.
_INLINE_PREFIXES = ("image/", "audio/", "video/")
_INLINE_TYPES = frozenset({"application/pdf", "text/plain"})


def serving_headers(
    content_type: str, *, filename: str | None = None, cache: str = "private, max-age=3600"
) -> dict[str, str]:
    """Headers for handing out a stored file from our own origin."""
    base = content_type.split(";")[0].strip().lower()
    inline = base != "image/svg+xml" and (
        base.startswith(_INLINE_PREFIXES) or base in _INLINE_TYPES
    )
    disposition = "inline" if inline else "attachment"
    if filename:
        disposition += f"; filename*=UTF-8''{quote(filename, safe='')}"
    headers = {
        "Content-Disposition": disposition,
        "Cache-Control": cache,
        "X-Content-Type-Options": "nosniff",
    }
    if not inline:
        headers["Content-Security-Policy"] = "sandbox"
    return headers


async def serve_file(
    url: str,
    *,
    part: str | None,
    content_type: str | None = None,
    filename: str | None = None,
    cache: str = "private, max-age=3600",
    only: str = "",
) -> Response:
    """Hand out the file at ``url`` from our own origin, as it arrives.

    ``part`` is the request's ``Range``: a player asks for one to move along
    an audio or a video, and Safari plays neither without it. ``only`` is how
    its type has to begin (``image/``). Raises ``httpx.HTTPError`` when the
    file can't be read or isn't of that type.
    """
    # Guarded: the URL can come from a widget visitor or an unverified
    # webhook, and whoever asks gets the body. As it is ("identity"), so its
    # length is the one announced.
    client = guarded_client(timeout=_READ_TIMEOUT)
    asked = {"Accept-Encoding": "identity", **({"Range": part} if part else {})}
    try:
        resp = await client.send(client.build_request("GET", url, headers=asked), stream=True)
        if resp.status_code != 416:
            resp.raise_for_status()
    except httpx.HTTPError:
        await client.aclose()
        raise

    if resp.status_code == 416:  # a part past the end
        await resp.aclose()
        await client.aclose()
        return Response(status_code=416)

    async def body() -> AsyncIterator[bytes]:
        try:
            async for chunk in resp.aiter_bytes():
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    content_type = content_type or resp.headers.get("content-type") or "application/octet-stream"
    if not content_type.startswith(only):
        await resp.aclose()
        await client.aclose()
        raise BlockedDestination(f"the file is not {only}*", request=resp.request)
    headers = serving_headers(content_type, filename=filename, cache=cache)
    if "content-encoding" not in resp.headers:
        for name in ("Accept-Ranges", "Content-Length", "Content-Range"):
            if name in resp.headers:
                headers[name] = resp.headers[name]
    return StreamingResponse(
        body(), status_code=resp.status_code, media_type=content_type, headers=headers
    )


__all__ = [
    "belongs_to",
    "is_inside",
    "object_url",
    "presigned_put_url",
    "serve_file",
    "serving_headers",
    "signed_read_url",
    "stored_key",
    "url_version",
]
