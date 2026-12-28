"""Whose an email address is: a code goes to it, and whoever writes it back
reads that mailbox.

A request is a random ``challenge`` the screen keeps, with its email and code
in Redis for :data:`CODE_SECONDS`. Nothing is written in the database until
the code comes back right.
"""

from __future__ import annotations

import json
import secrets

from redis import asyncio as redis_asyncio

from app.core.config import get_settings
from app.core.throttle import CODE_SECONDS, allow_code_try


def _redis() -> redis_asyncio.Redis:
    return redis_asyncio.from_url(get_settings().redis_url, decode_responses=True)


def _key(challenge: str) -> str:
    return f"email_code:{challenge}"


async def new_code(email: str, **asker: int) -> tuple[str, str]:
    """``(challenge, code)`` for ``email``: the challenge for the screen, the
    code for the mail. Only the same ``asker`` can use them (the chat, the
    person)."""
    challenge = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    async with _redis() as r:
        await r.set(
            _key(challenge),
            json.dumps({"asker": asker, "email": email, "code": code}),
            ex=CODE_SECONDS,
        )
    return challenge, code


async def email_proved(challenge: str, code: str, **asker: int) -> str | None:
    """The address whose code this is, once. None when it is wrong, expired,
    used, or was tried too many times: they aren't told which."""
    async with _redis() as r:
        stored = await r.get(_key(challenge))
        if stored is None or not await allow_code_try(challenge):
            return None
        asked = json.loads(stored)
        if asked["asker"] != asker or not secrets.compare_digest(
            asked["code"].encode(), code.encode()
        ):
            return None
        # Two requests at once with the right code: only one deletes it.
        return asked["email"] if await r.delete(_key(challenge)) else None


__all__ = ["CODE_SECONDS", "email_proved", "new_code"]
