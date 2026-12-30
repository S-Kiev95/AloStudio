"""The contract every network adapter implements.

The publishing domain never names a network: it asks the registry for the
adapter that owns an inbox (``supports``) or a channel or target
(``network``), and calls the methods below. Everything a network needs —
limits, API calls, error wording — lives in its adapter.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, ClassVar

import httpx
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.inboxes.models import Inbox
from app.domains.publishing.models import (
    CHANNEL_STATUS_RECONNECT,
    Publication,
    PublicationTarget,
    PublishingChannel,
)

#: The request may have reached the network before the connection failed, so
#: sending it again could post twice. One that never opened is safe to repeat.
MAYBE_SENT = (
    httpx.ReadTimeout,
    httpx.WriteTimeout,
    httpx.ReadError,
    httpx.WriteError,
    httpx.CloseError,
    httpx.RemoteProtocolError,
)


@dataclass
class PublishResult:
    """Outcome of publishing one target. Adapters return failures here
    instead of raising, so one network failing never stops the others."""

    ok: bool
    external_id: str | None = None
    permalink: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    # True when trying again later can succeed (rate limits, 5xx,
    # network errors); False for permissions, bad data or expired tokens.
    retryable: bool = False


@dataclass
class MetricsResult:
    """Figures read from a network, keyed by the normalised names of
    ``METRIC_KEYS`` / ``CHANNEL_METRIC_KEYS``. Like publishing, failures
    come back here (``error_message`` in Spanish) instead of raising.

    ``metrics`` is the current state (a post's lifetime figures, or a
    channel's followers today); ``daily`` holds per-day channel figures,
    each under the day they belong to: numbers, plus the
    ``CHANNEL_BREAKDOWN_KEYS`` as ``{dimension value: n}``. ``audience`` is
    who follows and who engages with the channel now, as
    ``{"followers"|"engaged": {"country"|"city"|"age"|"gender": {value: n}}}``."""

    ok: bool
    metrics: dict[str, int] = field(default_factory=dict)
    daily: dict[date, dict[str, Any]] = field(default_factory=dict)
    audience: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None


@dataclass
class RecentPost:
    """A post the network lists for the channel (see ``list_recent_posts``).
    ``kind`` is ``image``, ``carousel``, ``reel`` or ``video``;
    ``post_type`` is what ``fetch_external_metrics`` needs to read it."""

    external_id: str
    kind: str
    post_type: str
    published_at: datetime


@dataclass
class DeleteResult:
    """Outcome of taking a published target down from its network; like
    publishing, failures come back here (``error_message`` in Spanish)."""

    ok: bool
    error_message: str | None = None


@dataclass
class CommentsResult:
    """Comments of a published target, read live from the network: each is
    ``{id, author, author_avatar, text, published_at, like_count, replies}``
    (replies without their own ``replies``). Failures come back here with
    ``error_message`` in Spanish, like publishing."""

    ok: bool
    comments: list[dict[str, Any]] = field(default_factory=list)
    error_message: str | None = None


@dataclass
class Credentials:
    """What a network gives back for an authorized account: stored on the
    channel and never presented."""

    credentials: dict[str, Any]
    token_expires_at: datetime | None = None


@dataclass
class ConnectedAccount(Credentials):
    """The account a network just authorized, ready to become a channel
    (or to refresh the one it already is)."""

    external_id: str = ""
    name: str | None = None
    username: str | None = None
    avatar_url: str | None = None


@dataclass(frozen=True)
class ConnectionField:
    """One value the owner pastes to connect a channel by form."""

    name: str
    label: str
    help: str = ""
    secret: bool = False


@dataclass(frozen=True)
class PlugKind:
    """An automatic action a network can take on a channel's own posts once
    they reach a number of likes."""

    kind: str
    label: str
    description: str
    # The plug posts a text (a reply…): required, up to this many characters.
    message_max: int | None = None


class ChannelConnectionError(Exception):
    """A connection or token renewal the network refused; the message is
    in Spanish, for the owner."""


class PublishingAdapter(ABC):
    """One social network."""

    #: Stable key stored on ``PublicationTarget.network``.
    network: ClassVar[str]
    #: Name shown to connect a channel of a network that doesn't publish
    #: through an inbox; ``None`` for those that do.
    label: ClassVar[str | None] = None
    #: Networks connected by pasting values (a bot token, a webhook URL)
    #: instead of authorizing in the network: the values asked for, all
    #: required. Empty for networks that authorize.
    connection_fields: ClassVar[tuple[ConnectionField, ...]] = ()
    #: Automatic actions this network offers on a channel's posts.
    plug_kinds: ClassVar[tuple[PlugKind, ...]] = ()
    #: Comments on a published target can be read and answered here.
    supports_comments: ClassVar[bool] = False
    #: A published target can be taken down from the network here
    #: (``delete_post``). Elsewhere, deleting a publication only removes it
    #: from AloStudio and the post stays up on the network.
    supports_delete: ClassVar[bool] = False
    #: The network's rules don't let us give other software its data or a
    #: way to act on it: assistants and webhooks don't get what it returned,
    #: and what an outside assistant prepares for it stays a draft until a
    #: person publishes it in the panel.
    closed_to_outsiders: ClassVar[bool] = False
    #: The network's rules keep its figures to themselves: they aren't added
    #: to another network's, and nothing is predicted from them.
    figures_apart: ClassVar[bool] = False

    def supports(self, inbox: Inbox) -> bool:
        """Whether this adapter publishes through the inbox (networks that
        also message, like Instagram). Such inboxes get a channel of their
        own automatically; other networks connect their channels apart."""
        return False

    # -- Connecting a channel (networks with a ``label``) -------------------
    def missing_connection_settings(self) -> list[str]:
        """Installation settings that are still empty, so connecting can't
        work yet (shown to the owner by name)."""
        return []

    def authorize_url(self, *, state: str, redirect_uri: str) -> str:
        """Where the owner's browser goes to authorize an account."""
        raise NotImplementedError

    async def complete_authorization(self, *, code: str, redirect_uri: str) -> ConnectedAccount:
        """Trade the authorization code for the account and its
        credentials. Raises :class:`ChannelConnectionError`."""
        raise NotImplementedError

    async def complete_authorization_for_state(
        self, *, code: str, redirect_uri: str, state: str
    ) -> ConnectedAccount:
        """``complete_authorization`` for a network that ties the code to the
        flow that asked for it (PKCE): ``state`` is the flow's signed state."""
        return await self.complete_authorization(code=code, redirect_uri=redirect_uri)

    async def connect_with_fields(self, values: dict[str, str]) -> ConnectedAccount:
        """Check the pasted ``connection_fields`` with the network and return
        the account they reach. Raises :class:`ChannelConnectionError`."""
        raise NotImplementedError

    async def refresh_credentials(self, channel: PublishingChannel) -> Credentials | None:
        """Fresh credentials before the stored ones expire, or ``None`` when
        the network's don't. Raises :class:`ChannelConnectionError` when
        they can't be renewed and the owner has to connect again."""
        return None

    async def run_plug(
        self,
        session: AsyncSession,
        *,
        kind: str,
        target: PublicationTarget,
        message: str | None,
    ) -> PublishResult:
        """Carry out one of ``plug_kinds`` on a published target. Like
        ``publish``, failures come back in the result."""
        raise NotImplementedError

    def text_length(self, text: str) -> int:
        """Length of ``text`` as the network counts it against its limits.
        Characters by default; a network that counts some of them as more
        (Threads and its emoji) says so here."""
        return len(text)

    @abstractmethod
    def validate(self, publication: Publication, target: PublicationTarget) -> list[str]:
        """Human-readable problems (Spanish) that would make the network
        reject the target. Empty list when it can be published."""

    @abstractmethod
    async def publish(
        self,
        session: AsyncSession,
        publication: Publication,
        target: PublicationTarget,
    ) -> PublishResult:
        """Publish one target. Must not raise on network-side errors."""

    async def compose_info(
        self, session: AsyncSession, channel: PublishingChannel
    ) -> dict[str, Any] | None:
        """What the editor needs to know about the account right before
        composing a post for it (TikTok asks to show who posts and to build
        the privacy options from the account's own). ``None`` when the
        network needs nothing."""
        return None

    async def list_comments(
        self, session: AsyncSession, target: PublicationTarget
    ) -> CommentsResult:
        """The comments on a published target (networks that
        ``supports_comments``), newest first."""
        raise NotImplementedError

    async def reply_to_comment(
        self,
        session: AsyncSession,
        target: PublicationTarget,
        *,
        comment_id: str,
        text: str,
    ) -> CommentsResult:
        """Answer a comment as the channel; the new reply comes back as the
        only item of ``comments``."""
        raise NotImplementedError

    async def delete_post(
        self, session: AsyncSession, target: PublicationTarget
    ) -> DeleteResult:
        """Take a published target down from the network (networks that
        ``supports_delete``). A post that is already gone counts as deleted."""
        raise NotImplementedError

    async def fetch_post_metrics(
        self, session: AsyncSession, target: PublicationTarget
    ) -> MetricsResult | None:
        """Engagement figures of a published target. ``None`` when the
        network offers none."""
        return None

    async def fetch_channel_metrics(
        self, session: AsyncSession, channel: PublishingChannel, *, days: list[date]
    ) -> MetricsResult | None:
        """Account-level figures of the channel: followers now, and per-day
        views/reach/interactions for ``days`` when the network reports them
        (re-read a few days back: networks finish a day late). ``None``
        when the network offers none."""
        return None

    async def list_recent_posts(
        self, session: AsyncSession, channel: PublishingChannel, *, since: datetime
    ) -> list[RecentPost] | None:
        """The channel's posts published since ``since``, from AloStudio or
        not, newest first. ``None`` when the network can't list them (or
        failed this time)."""
        return None

    async def fetch_external_metrics(
        self, session: AsyncSession, channel: PublishingChannel, post: RecentPost
    ) -> MetricsResult | None:
        """Lifetime figures of a post from ``list_recent_posts``."""
        return None


async def channel_inbox(session: AsyncSession, channel_id: int) -> Inbox | None:
    """The inbox a channel publishes through, for adapters that ``support``
    inboxes. ``None`` when the channel or its inbox is gone."""
    channel = await session.get(PublishingChannel, channel_id)
    if channel is None or channel.inbox_id is None:
        return None
    return await session.get(Inbox, channel.inbox_id)


async def renew_access(
    adapter: PublishingAdapter,
    session: AsyncSession,
    channel: PublishingChannel,
    *,
    expired: Callable[[dict[str, Any]], bool],
) -> bool:
    """Renew the channel's access when it is over; ``False`` when the network
    can't right now. Raises :class:`ChannelConnectionError`.

    One at a time and saved on its own: the networks that use this replace
    the refresh token on each renewal, so two posts due together must not
    both spend the same one, nor a post that fails later undo the new one."""
    async with AsyncSession(session.bind, expire_on_commit=False, autoflush=False) as own:
        # ``key_share``: posts for this channel can still be written meanwhile.
        stored = await own.get(
            PublishingChannel, channel.id, with_for_update={"key_share": True}
        )
        if stored is not None and expired(stored.credentials or {}):
            fresh = await adapter.refresh_credentials(stored)
            if fresh is None:
                return False
            stored.credentials = fresh.credentials
            stored.token_expires_at = fresh.token_expires_at
            own.add(stored)
            await own.commit()
    await session.refresh(channel)
    return True


async def mark_reconnect(session: AsyncSession, channel_id: int, message: str) -> None:
    """Flag a channel whose credentials the network stopped accepting: it
    can't be chosen to publish until the owner connects it again."""
    channel = await session.get(PublishingChannel, channel_id)
    if channel is None:
        return
    channel.status = CHANNEL_STATUS_RECONNECT
    channel.status_message = message
    session.add(channel)
    await session.flush()


def target_text(publication: Publication, target: PublicationTarget) -> str:
    """The text a target goes out with: its override, or the shared one."""
    if target.content_override is not None:
        return target.content_override
    return publication.content or ""


__all__ = [
    "MAYBE_SENT",
    "ChannelConnectionError",
    "CommentsResult",
    "ConnectedAccount",
    "ConnectionField",
    "Credentials",
    "MetricsResult",
    "PlugKind",
    "PublishResult",
    "PublishingAdapter",
    "RecentPost",
    "channel_inbox",
    "mark_reconnect",
    "renew_access",
    "target_text",
]
