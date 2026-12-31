"""A ceiling on failed sign-ins.

The login answers on a public URL, and nothing slowed down someone trying
passwords against it — bcrypt made each guess cost a few milliseconds, not
a lock. This counts *failures* in Redis over a fixed window, on two keys:

* **per account** (``email``) — the brute-force case: one address, many
  passwords. After :data:`EMAIL_LIMIT` failures the address answers 429
  until the window passes, *even with the right password*, so the correct
  guess does not tell the attacker it was correct.
* **per client address** — spraying: one source, many addresses. Looser,
  because an office behind one NAT is many people.

Only failures count, and a success clears the account's counter, so a
person who mistypes twice and then gets it right starts clean.

Two decisions that matter more than the numbers:

* **The address is only believed from our own proxies.** Browsers reach the
  backend through the Next BFF on the same host, often with others in front
  (nginx, Traefik in Docker), so every request arrives from ``127.0.0.1`` or
  a private address. Keying on that would put every visitor in one bucket
  and let one attacker lock *everyone* out. So the client address is the
  last one in ``X-Forwarded-For`` that is not ours, and only when the peer
  is; when there is no real address, the per-address limit is skipped rather
  than applied to the whole world. The per-account limit still holds.
* **Fails open.** If Redis is down the login keeps working, with a
  warning in the log. Locking every user out because a cache is
  restarting would be worse than the risk this closes.

The per-account lock can be used to keep a known user out for fifteen
minutes by failing on purpose. That is the usual price of this kind of
limit, and the window is kept short because of it.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from ipaddress import ip_address, ip_network
from zoneinfo import ZoneInfo

from redis import asyncio as redis_asyncio
from redis.exceptions import RedisError
from starlette.requests import Request

from app.core.config import get_settings

log = logging.getLogger(__name__)

WINDOW_SECONDS = 15 * 60
EMAIL_LIMIT = 10
IP_LIMIT = 30

# Where our own proxies are: this host and the private networks around it.
_OURS = tuple(
    ip_network(net)
    for net in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
)

# One client per event loop: an asyncio Redis connection belongs to the loop
# that opened it, and reusing it from another (tests run one loop per test)
# raises instead of failing over to the open path.
_clients: dict[int, redis_asyncio.Redis] = {}


def _redis() -> redis_asyncio.Redis:
    loop_id = id(asyncio.get_running_loop())
    client = _clients.get(loop_id)
    if client is None:
        client = _clients[loop_id] = redis_asyncio.from_url(
            get_settings().redis_url,
            decode_responses=True,
            # Short on purpose: this sits in front of every sign-in, and a
            # Redis that does not answer must cost milliseconds, not seconds.
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
    return client


def _is_ours(hop: str) -> bool:
    try:
        address = ip_address(hop)
    except ValueError:
        return hop == "localhost"
    address = getattr(address, "ipv4_mapped", None) or address
    return any(address in net for net in _OURS)


def client_address(request: Request) -> str | None:
    """The visitor's address, or ``None`` when we cannot know it."""
    hops = request.headers.get("x-forwarded-for", "").split(",")
    if request.client:
        hops.append(request.client.host)
    # From the nearest back: the first one that isn't ours is who reached our
    # proxies. Whatever comes before it, they may have written themselves.
    for hop in reversed(hops):
        if (hop := hop.strip()) and not _is_ours(hop):
            return hop
    return None


def _digest(email: str) -> str:
    return hashlib.sha256(email.encode("utf-8")).hexdigest()[:32]


def _keys(email: str, address: str | None) -> list[tuple[str, int]]:
    keys = [(f"throttle:login:email:{_digest(email)}", EMAIL_LIMIT)]
    if address:
        keys.append((f"throttle:login:ip:{address}", IP_LIMIT))
    return keys


@dataclass(frozen=True, slots=True)
class Verdict:
    allowed: bool
    retry_after: int = 0


async def check(email: str, address: str | None) -> Verdict:
    """Whether a sign-in attempt may proceed at all."""
    try:
        r = _redis()
        for key, limit in _keys(email, address):
            count = await r.get(key)
            if count is not None and int(count) >= limit:
                ttl = await r.ttl(key)
                return Verdict(False, max(int(ttl), 1))
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)
    return Verdict(True)


async def record_failure(email: str, address: str | None) -> None:
    try:
        r = _redis()
        for key, _limit in _keys(email, address):
            count = await r.incr(key)
            if count == 1:
                await r.expire(key, WINDOW_SECONDS)
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)


# Self-serve signup (F2 multitenant): new accounts per client address
# per window. Counted on every attempt, not only failures: each one sends a
# confirmation email.
SIGNUP_LIMIT = 5
SIGNUP_WINDOW_SECONDS = 3600

# The mails about an account that anybody can have sent to any address: the
# link for a new password, the one to confirm a signup, the code for a new
# email. Per hour, each kind on its own.
MAILS_PER_EMAIL = 5
MAILS_PER_ADDRESS = 20

OAUTH_REGISTER_LIMIT = 20
OAUTH_REGISTER_WINDOW_SECONDS = 3600

MCP_READ_LIMIT = 60
MCP_WRITE_LIMIT = 15
MCP_WINDOW_SECONDS = 60
# The same operation asked for again by the same assistant (a retry after a cut
# connection, a loop) is done once: until it stops asking for this long.
MCP_REPEAT_SECONDS = 600
# How long one may take. If its worker dies, it can be asked for again after.
MCP_RUNNING_SECONDS = 120


# The website chat (F22): its endpoints are public, anybody can call them.
# ``action: (per address, per inbox, window in seconds)``. The second one
# holds when the address is unknown or made up.
WIDGET_LIMITS: dict[str, tuple[int, int, int]] = {
    "visitor": (30, 300, 3600),
    "message": (60, 300, 60),
    "upload": (60, 200, 3600),
    "code": (10, 200, 3600),
    "call": (20, 200, 3600),
    "rating": (60, 600, 3600),
    "google": (30, 300, 3600),
}

# The codes that prove an email (``app/core/email_code.py``). A visitor's per
# address too, so nobody's mailbox gets flooded from many places; and few
# tries, for six digits.
CODE_SECONDS = 600
CODES_PER_EMAIL = 5
CODE_TRIES = 5

# Google's Gmail MCP server (F24): the free units a day, for the whole
# installation, and how many of them one account may take.
GMAIL_MCP_DAILY = 5000
GMAIL_MCP_DAILY_PER_ACCOUNT = 1000


async def _allow(key: str, limit: int, window_seconds: int, units: int = 1) -> bool:
    """Count ``units`` more on ``key`` and say whether they fit; fails open."""
    try:
        r = _redis()
        count = await r.incrby(key, units)
        if count == units:
            await r.expire(key, window_seconds)
        return int(count) <= limit
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)
        return True


async def allow_signup(address: str | None) -> bool:
    """Whether one more signup from ``address`` may go ahead. Unknown
    addresses are not limited (see :func:`client_address`); fails open."""
    return not address or await _allow(
        f"throttle:signup:ip:{address}", SIGNUP_LIMIT, SIGNUP_WINDOW_SECONDS
    )


async def allow_account_mail(kind: str, email: str, address: str | None) -> bool:
    """Whether one more mail of that ``kind`` may go to ``email``, asked for
    from ``address``. Counted whether or not the email has an account, so the
    answer doesn't tell; fails open."""
    if address and not await _allow(
        f"throttle:mail:{kind}:ip:{address}", MAILS_PER_ADDRESS, 3600
    ):
        return False
    return await _allow(
        f"throttle:mail:{kind}:email:{_digest(email)}", MAILS_PER_EMAIL, 3600
    )


async def allow_oauth_register(address: str | None) -> bool:
    """Rate limit RFC 7591 dynamic client registrations per IP; fails open."""
    return not address or await _allow(
        f"throttle:oauth_register:ip:{address}",
        OAUTH_REGISTER_LIMIT,
        OAUTH_REGISTER_WINDOW_SECONDS,
    )


async def allow_widget(action: str, *, inbox_id: int | None, address: str | None) -> bool:
    """Whether a website visitor may do ``action`` once more; fails open."""
    per_address, per_inbox, window = WIDGET_LIMITS[action]
    key = f"throttle:widget:{action}:{inbox_id}"
    if address and not await _allow(f"{key}:ip:{address}", per_address, window):
        return False
    return await _allow(key, per_inbox, window)


async def allow_widget_code(email: str) -> bool:
    """Whether one more code may go to ``email`` this hour; fails open."""
    return await _allow(
        f"throttle:widget:code:email:{_digest(email)}", CODES_PER_EMAIL, 3600
    )


async def allow_code_try(challenge: str) -> bool:
    """Whether a code may be tried once more against ``challenge``."""
    return await _allow(f"throttle:code:try:{challenge}", CODE_TRIES, CODE_SECONDS)


async def allow_gmail_mcp(account_id: int, units: int) -> bool:
    """Whether the account may spend ``units`` more of Google's quota today
    (its day ends at midnight in California); fails open."""
    key = f"throttle:gmail_mcp:{datetime.now(ZoneInfo('America/Los_Angeles')):%Y%m%d}"
    two_days = 2 * 24 * 3600
    if not await _allow(f"{key}:{account_id}", GMAIL_MCP_DAILY_PER_ACCOUNT, two_days, units):
        return False
    return await _allow(key, GMAIL_MCP_DAILY, two_days, units)


async def allow_mcp_call(
    account_id: int, token_key: str, *, is_write: bool
) -> Verdict:
    """Per-(account, token) rate limit on MCP tool calls (60 reads/min,
    15 writes/min). Fails open when Redis is unreachable."""
    digest = hashlib.sha256(token_key.encode("utf-8")).hexdigest()[:24]
    kind = "w" if is_write else "r"
    limit = MCP_WRITE_LIMIT if is_write else MCP_READ_LIMIT
    key = f"throttle:mcp:{kind}:{account_id}:{digest}"
    try:
        r = _redis()
        count = await r.incr(key)
        if count == 1:
            await r.expire(key, MCP_WINDOW_SECONDS)
        if int(count) > limit:
            ttl = await r.ttl(key)
            return Verdict(False, max(int(ttl), 1))
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)
    return Verdict(True)


async def claim_mcp_call(key: str) -> str | None:
    """``None``: nobody asked for this, go ahead. Otherwise the answer the first
    one got (:func:`settle_mcp_call`), or ``""`` while it runs. Fails open."""
    key = f"throttle:mcp:done:{key}"
    try:
        r = _redis()
        if await r.set(key, "", nx=True, ex=MCP_RUNNING_SECONDS):
            return None
        answer = await r.get(key)
        if answer:
            await r.expire(key, MCP_REPEAT_SECONDS)
        return answer
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)
        return None


async def settle_mcp_call(key: str, answer: str | None) -> None:
    """Keep the ``answer`` for whoever asks for the same again. ``None``: it was
    not done, so it can be asked for right away."""
    key = f"throttle:mcp:done:{key}"
    try:
        if answer is None:
            await _redis().delete(key)
        else:
            await _redis().set(key, answer, ex=MCP_REPEAT_SECONDS)
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)


async def record_success(email: str) -> None:
    try:
        await _redis().delete(_keys(email, None)[0][0])
    except (RedisError, OSError) as exc:
        log.warning("throttle.unavailable err=%s", type(exc).__name__)


__all__ = [
    "CODE_SECONDS",
    "EMAIL_LIMIT",
    "GMAIL_MCP_DAILY",
    "GMAIL_MCP_DAILY_PER_ACCOUNT",
    "IP_LIMIT",
    "MAILS_PER_ADDRESS",
    "MAILS_PER_EMAIL",
    "MCP_READ_LIMIT",
    "MCP_REPEAT_SECONDS",
    "MCP_RUNNING_SECONDS",
    "MCP_WINDOW_SECONDS",
    "MCP_WRITE_LIMIT",
    "OAUTH_REGISTER_LIMIT",
    "OAUTH_REGISTER_WINDOW_SECONDS",
    "SIGNUP_LIMIT",
    "SIGNUP_WINDOW_SECONDS",
    "WIDGET_LIMITS",
    "WINDOW_SECONDS",
    "Verdict",
    "allow_account_mail",
    "allow_code_try",
    "allow_gmail_mcp",
    "allow_mcp_call",
    "allow_oauth_register",
    "allow_signup",
    "allow_widget",
    "allow_widget_code",
    "check",
    "claim_mcp_call",
    "client_address",
    "record_failure",
    "record_success",
    "settle_mcp_call",
]
