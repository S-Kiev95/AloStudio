"""A person's photo: where it is kept and who gets to see it.

The object store is private, so the address the file has there
(``users.avatar_url``) is no use to a browser. What the API gives is a link
to ``GET /api/v1/users/{id}/avatar``: one per person, the same in every
account they are in.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.storage import is_inside, stored_key, url_version
from app.domains.uploads.email_assets_router import email_asset_url
from app.domains.uploads.images import to_instagram_jpeg
from app.domains.uploads.service import store_file
from app.domains.users.models import AccountUser, User

# A phone's photo weighs megabytes, and a conversation shows one next to each
# answer.
MAX_EDGE = 512


def _route(user: User) -> str:
    return f"/api/backend/api/v1/users/{user.id}/avatar"


def avatar_link(user: User) -> str:
    """What a browser with a session opens; ``""`` without a photo."""
    url = user.avatar_url or ""
    if stored_key(url) is None:  # none, or one from elsewhere
        return url
    return f"{_route(user)}?v={url_version(url)}"


def is_avatar_link(user: User, url: str) -> bool:
    """Whether ``url`` is what :func:`avatar_link` gave, now or before."""
    return url.partition("?")[0] == _route(user)


async def _account_ids(session: AsyncSession, user_id: int | None) -> set[int | None]:
    stmt = select(AccountUser.account_id).where(
        AccountUser.user_id == user_id, col(AccountUser.account_id).is_not(None)
    )
    return set((await session.exec(stmt)).all())


def _own_file(
    user_id: int | None, account_ids: set[int | None], stored_url: str | None
) -> str | None:
    """The key of their photo, when the file is theirs to show:
    ``avatar_url`` is whatever they sent. Theirs is what was kept as their
    photo or, as it was done before, uploaded in an account they are in."""
    key = stored_key(stored_url or "")
    folders = (f"users/{user_id}", *(f"accounts/{account_id}" for account_id in account_ids))
    return key if key and any(is_inside(key, folder) for folder in folders) else None


async def avatar_key(
    session: AsyncSession, *, user_id: int, viewer_id: int | None
) -> str | None:
    """Where the photo of ``user_id`` is kept, if ``viewer_id`` may see it:
    it is theirs, or they share an account."""
    accounts = await _account_ids(session, user_id)
    if user_id != viewer_id and accounts.isdisjoint(await _account_ids(session, viewer_id)):
        return None
    url = (await session.exec(select(User.avatar_url).where(User.id == user_id))).first()
    return _own_file(user_id, accounts, url)


def public_avatar_url(user: User) -> str:
    """For an email: whoever reads it has no session, and may do it in years.
    Only a photo that :func:`store_avatar` kept: one from before is the file
    as it left the phone, which may say where it was taken."""
    url = user.avatar_url or ""
    key = stored_key(url)
    if key is None:
        return url
    return email_asset_url(key) if is_inside(key, f"users/{user.id}") else ""


async def store_avatar(user: User, data: bytes) -> None:
    """Keep ``data`` as their photo, small and without what a phone writes in
    the file (where it was taken, say). It is the person's and not of the
    account they happen to be in, so it stays with them.

    Raises :class:`~app.domains.uploads.images.ImageConversionError`.
    """
    jpeg = await asyncio.to_thread(to_instagram_jpeg, data, max_edge=MAX_EDGE)
    key = f"users/{user.id}/avatar/{uuid4().hex}.jpg"
    user.avatar_url = await store_file(key, jpeg, content_type="image/jpeg")


__all__ = ["avatar_key", "avatar_link", "is_avatar_link", "public_avatar_url", "store_avatar"]
