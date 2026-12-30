"""JSON shapes for publications, their targets and publishable channels."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.media_library import service as media_library
from app.domains.publishing.adapters import adapter_for_network, closed_to_outsiders
from app.domains.publishing.models import (
    Publication,
    PublicationSet,
    PublicationTarget,
    PublishingAutopost,
    PublishingChannel,
    PublishingPlug,
    PublishingPlugRun,
    PublishingSignature,
)
from app.domains.publishing.service import channels_by_id, targets_by_publication


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def present_channel(channel: PublishingChannel) -> dict[str, Any]:
    """Never includes ``credentials``."""
    return {
        "id": channel.id,
        "network": channel.network,
        "name": channel.name,
        "username": channel.username,
        "avatar_url": channel.avatar_url,
        "inbox_id": channel.inbox_id,
        "status": channel.status,
        "status_message": channel.status_message,
    }


def _present_target(target: PublicationTarget, channel: PublishingChannel | None) -> dict[str, Any]:
    return {
        "id": target.id,
        "channel": (
            present_channel(channel)
            if channel is not None
            else {"id": target.channel_id, "network": target.network, "name": None}
        ),
        "settings": target.settings or {},
        "content_override": target.content_override,
        "state": target.state,
        "external_id": target.external_id,
        "permalink": target.permalink,
        "error_code": target.error_code,
        "error_message": target.error_message,
        "attempts": target.attempts,
        "published_at": _iso(target.published_at),
        "metrics": target.metrics or {},
        "metrics_updated_at": _iso(target.metrics_updated_at),
        "metrics_error": target.metrics_error,
        "supports_comments": _supports_comments(target.network),
        # Deleting the publication takes this target down from its network
        # too; elsewhere the post stays up there.
        "supports_delete": _supports_delete(target.network),
        # What went wrong after it was published (a YouTube thumbnail…).
        "warnings": list((target.extra or {}).get("warnings") or []),
    }


def _supports_comments(network: str) -> bool:
    adapter = adapter_for_network(network)
    return bool(adapter and adapter.supports_comments)


def _supports_delete(network: str) -> bool:
    adapter = adapter_for_network(network)
    return bool(adapter and adapter.supports_delete)


def present_publication(
    publication: Publication,
    targets: list[PublicationTarget],
    channels: dict[int, PublishingChannel],
) -> dict[str, Any]:
    return {
        "id": publication.id,
        "account_id": publication.account_id,
        "content": publication.content,
        "media": publication.media or [],
        "scheduled_for": _iso(publication.scheduled_for),
        "state": publication.state,
        "created_by_id": publication.created_by_id,
        "published_at": _iso(publication.published_at),
        "created_at": _iso(publication.created_at),
        "updated_at": _iso(publication.updated_at),
        "targets": [_present_target(t, channels.get(t.channel_id)) for t in targets],
    }


# What a target only has because its network returned it.
_FROM_THE_NETWORK: dict[str, Any] = {
    "external_id": None,
    "permalink": None,
    "error_code": None,
    "error_message": None,
    "metrics": {},
    "metrics_updated_at": None,
    "metrics_error": None,
    "warnings": [],
}


def channel_for_outsiders(channel: dict[str, Any]) -> dict[str, Any]:
    """A presented channel as an assistant sees it. One of a network that is
    closed to them (``closed_to_outsiders``) is only its id, network and
    status, enough to prepare a draft for it."""
    adapter = adapter_for_network(channel["network"])
    if adapter is None or not adapter.closed_to_outsiders:
        return channel
    return {
        **channel,
        "name": adapter.label,
        "username": None,
        "avatar_url": None,
        "status_message": None,
    }


def publication_for_outsiders(publication: dict[str, Any]) -> dict[str, Any]:
    """A presented publication (or set) as an assistant sees it: the targets
    of a closed network keep what was written here and their state, without
    what the network returned (the playlist was picked from its list)."""
    targets = []
    for target in publication["targets"]:
        channel = target["channel"]
        if channel is not None and closed_to_outsiders(channel["network"]):
            target = {k: _FROM_THE_NETWORK.get(k, v) for k, v in target.items()}
            target["channel"] = channel_for_outsiders(channel)
            target["settings"] = {
                k: v for k, v in target["settings"].items() if k != "playlist_id"
            }
        targets.append(target)
    return {**publication, "targets": targets}


async def present_publications(
    session: AsyncSession, publications: list[Publication]
) -> list[dict[str, Any]]:
    """Batch-loads targets and their channels (no query per row)."""
    ids = [p.id for p in publications if p.id is not None]
    targets = await targets_by_publication(session, publication_ids=ids)
    channels = await channels_by_id(
        session,
        channel_ids=list({t.channel_id for group in targets.values() for t in group}),
    )
    return [
        present_publication(p, targets.get(p.id, []), channels)  # type: ignore[arg-type]
        for p in publications
    ]


async def present_one_publication(
    session: AsyncSession, publication: Publication
) -> dict[str, Any]:
    return (await present_publications(session, [publication]))[0]


def present_autopost(autopost: PublishingAutopost) -> dict[str, Any]:
    return {
        "id": autopost.id,
        "name": autopost.name,
        "feed_url": autopost.feed_url,
        "mode": autopost.mode,
        "active": autopost.active,
        "start_with_latest": autopost.start_with_latest,
        "channel_ids": autopost.channel_ids or [],
        "last_checked_at": _iso(autopost.last_checked_at),
        "last_error": autopost.last_error,
        "created_at": _iso(autopost.created_at),
        "updated_at": _iso(autopost.updated_at),
    }


def present_plug(plug: PublishingPlug, runs: list[PublishingPlugRun]) -> dict[str, Any]:
    """With its last few runs, newest first."""
    return {
        "id": plug.id,
        "channel_id": plug.channel_id,
        "kind": plug.kind,
        "likes_threshold": plug.likes_threshold,
        "message": plug.message,
        "active": plug.active,
        "runs": [
            {
                "target_id": run.target_id,
                "ok": run.ok,
                "error_message": run.error_message,
                "ran_at": _iso(run.created_at),
            }
            for run in runs[:10]
        ],
        "created_at": _iso(plug.created_at),
        "updated_at": _iso(plug.updated_at),
    }


def present_signature(signature: PublishingSignature) -> dict[str, Any]:
    return {
        "id": signature.id,
        "content": signature.content,
        "auto_add": signature.auto_add,
        "created_at": _iso(signature.created_at),
        "updated_at": _iso(signature.updated_at),
    }


async def present_sets(session: AsyncSession, sets: list[PublicationSet]) -> list[dict[str, Any]]:
    """Batch-loads the sets' channels and library files. A channel removed
    since the set was saved shows as ``null``; a library file, with its
    one-hour preview link."""
    payloads = [s.payload or {} for s in sets]
    channels = await channels_by_id(
        session,
        channel_ids=list({t["channel_id"] for p in payloads for t in p.get("targets") or []}),
    )
    assets = {}
    if sets:
        assets = await media_library.get_assets(
            session,
            account_id=sets[0].account_id,
            asset_ids=[
                m["media_id"]
                for p in payloads
                for m in p.get("media") or []
                if m.get("media_id") is not None
            ],
        )

    def media(item: dict[str, Any]) -> dict[str, Any]:
        asset = assets.get(item.get("media_id")) if item.get("media_id") else None
        if asset is not None:
            return {
                "media_id": asset.id,
                "type": asset.kind,
                "url": media_library.asset_preview_url(asset),
            }
        return item

    return [
        {
            "id": s.id,
            "name": s.name,
            "content": p.get("content"),
            "media": [media(m) for m in p.get("media") or []],
            "targets": [
                {
                    "channel_id": t["channel_id"],
                    "channel": (
                        present_channel(channels[t["channel_id"]])
                        if t["channel_id"] in channels
                        else None
                    ),
                    "settings": t.get("settings") or {},
                    "content_override": t.get("content_override"),
                }
                for t in p.get("targets") or []
            ],
            "created_at": _iso(s.created_at),
            "updated_at": _iso(s.updated_at),
        }
        for s, p in zip(sets, payloads, strict=True)
    ]


__all__ = [
    "channel_for_outsiders",
    "present_autopost",
    "present_channel",
    "present_one_publication",
    "present_plug",
    "present_publication",
    "present_publications",
    "present_sets",
    "present_signature",
    "publication_for_outsiders",
]
