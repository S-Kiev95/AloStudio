"""Registry of network adapters.

Adding a network means writing an adapter module and listing it in
``_ADAPTERS``; nothing else in the publishing domain changes.
"""

from __future__ import annotations

from app.domains.inboxes.models import Inbox
from app.domains.publishing.adapters.base import (
    ChannelConnectionError,
    CommentsResult,
    ConnectedAccount,
    ConnectionField,
    Credentials,
    DeleteResult,
    MetricsResult,
    PlugKind,
    PublishingAdapter,
    PublishResult,
    RecentPost,
    channel_inbox,
    mark_reconnect,
    target_text,
)
from app.domains.publishing.adapters.discord import DiscordAdapter
from app.domains.publishing.adapters.facebook_page import FacebookPageAdapter
from app.domains.publishing.adapters.instagram import InstagramAdapter
from app.domains.publishing.adapters.linkedin import LinkedInAdapter
from app.domains.publishing.adapters.slack import SlackAdapter
from app.domains.publishing.adapters.telegram import TelegramAdapter
from app.domains.publishing.adapters.threads import ThreadsAdapter
from app.domains.publishing.adapters.tiktok import TikTokAdapter
from app.domains.publishing.adapters.x import XAdapter
from app.domains.publishing.adapters.youtube import YouTubeAdapter

_ADAPTERS: tuple[PublishingAdapter, ...] = (
    InstagramAdapter(),
    FacebookPageAdapter(),
    ThreadsAdapter(),
    LinkedInAdapter(),
    TikTokAdapter(),
    YouTubeAdapter(),
    XAdapter(),
    TelegramAdapter(),
    DiscordAdapter(),
    SlackAdapter(),
)


def adapter_for_network(network: str) -> PublishingAdapter | None:
    for adapter in _ADAPTERS:
        if adapter.network == network:
            return adapter
    return None


def closed_to_outsiders(network: str) -> bool:
    adapter = adapter_for_network(network)
    return adapter is not None and adapter.closed_to_outsiders


def figures_apart(network: str) -> bool:
    adapter = adapter_for_network(network)
    return adapter is not None and adapter.figures_apart


def all_adapters() -> tuple[PublishingAdapter, ...]:
    return _ADAPTERS


def connectable_adapters() -> list[PublishingAdapter]:
    """Networks whose channels are connected apart from inboxes."""
    return [adapter for adapter in _ADAPTERS if adapter.label is not None]


def adapter_for_inbox(inbox: Inbox) -> PublishingAdapter | None:
    for adapter in _ADAPTERS:
        if adapter.supports(inbox):
            return adapter
    return None


__all__ = [
    "ChannelConnectionError",
    "CommentsResult",
    "ConnectedAccount",
    "ConnectionField",
    "Credentials",
    "DeleteResult",
    "MetricsResult",
    "PlugKind",
    "PublishResult",
    "PublishingAdapter",
    "RecentPost",
    "adapter_for_inbox",
    "adapter_for_network",
    "all_adapters",
    "channel_inbox",
    "closed_to_outsiders",
    "connectable_adapters",
    "figures_apart",
    "mark_reconnect",
    "target_text",
]
