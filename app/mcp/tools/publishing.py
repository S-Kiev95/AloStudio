"""MCP tools — multi-network publishing and the media library it draws on."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from tempfile import SpooledTemporaryFile
from typing import Annotated, Any

import httpx
from fastapi import UploadFile
from fastmcp import FastMCP
from pydantic import Field
from starlette.datastructures import Headers

from app.core.errors import ChatwootHTTPException
from app.core.outbound import guarded_client
from app.domains.media_library import service as media_svc
from app.domains.media_library.presenters import present_asset
from app.domains.publishing import analytics, connections, presets
from app.domains.publishing import service as svc
from app.domains.publishing.adapters import closed_to_outsiders
from app.domains.publishing.models import (
    PUBLICATION_STATE_DRAFT,
    TARGET_STATE_FAILED,
    Publication,
    PublicationTarget,
)
from app.domains.publishing.presenters import (
    channel_for_outsiders,
    present_channel,
    present_one_publication,
    present_publications,
    present_sets,
    present_signature,
    publication_for_outsiders,
)
from app.domains.uploads.service import MAX_UPLOAD_BYTES
from app.mcp.context import current_mcp_context
from app.mcp.permissions import requires
from app.mcp.scopes import (
    ensure_plan_allows_publication,
    ensure_plan_allows_publishing_channels,
)


def _as_value_error(exc: ChatwootHTTPException) -> ValueError:
    detail = exc.detail
    if not isinstance(detail, dict):
        return ValueError(str(detail))
    msg = detail.get("message") or detail.get("error") or str(detail)
    errors = detail.get("errors")
    if errors:
        msg = f"{msg}: {'; '.join(errors)}"
    return ValueError(msg)


def _parse_datetime(raw: str | None, field: str) -> datetime | None:
    if raw is None:
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO 8601 datetime") from exc


async def _download(url: str, filename: str | None) -> UploadFile:
    """Fetch a public file to disk, refusing private addresses (outbound
    guard) and anything over the media library's largest size."""
    try:
        async with (
            guarded_client(timeout=30.0, follow_redirects=True) as client,
            client.stream("GET", url) as resp,
        ):
            if resp.status_code >= 400:
                raise ValueError(f"could not download the file (HTTP {resp.status_code})")
            content_type = (resp.headers.get("content-type") or "").split(";", 1)[0]
            file = UploadFile(
                SpooledTemporaryFile(max_size=1024 * 1024),  # noqa: SIM115 (the UploadFile's)
                size=0,
                filename=filename,
                headers=Headers({"content-type": content_type}),
            )
            async for chunk in resp.aiter_bytes():
                await file.write(chunk)
                if (file.size or 0) > MAX_UPLOAD_BYTES:
                    raise ValueError("the file is too big for the media library")
    except httpx.HTTPError as exc:
        raise ValueError(f"could not download the file: {exc}") from exc
    await file.seek(0)
    return file


_WAITS_FOR_APPROVAL = (
    "Es un borrador, no se publicó: YouTube pide que una persona apruebe cada video. "
    "Un administrador de la cuenta lo revisa y lo programa en AloStudio → Calendario."
)


def _needs_a_person(networks: Iterable[str]) -> bool:
    """Whether an outside assistant can't act on one of these networks. The
    panel's Agent already had the person confirm."""
    return current_mcp_context().auth_kind != "panel" and any(
        closed_to_outsiders(network) for network in networks
    )


async def _targets(publication_id: int) -> list[PublicationTarget]:
    session = current_mcp_context().session
    return (await svc.targets_by_publication(session, publication_ids=[publication_id]))[
        publication_id
    ]


async def _present(publication: Publication) -> dict[str, Any]:
    session = current_mcp_context().session
    shown = publication_for_outsiders(await present_one_publication(session, publication))
    if publication.state == PUBLICATION_STATE_DRAFT and _needs_a_person(
        t["channel"]["network"] for t in shown["targets"]
    ):
        shown["note"] = _WAITS_FOR_APPROVAL
    return shown


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="list_publication_channels")
    @requires("read")
    async def list_publication_channels() -> dict[str, Any]:
        """Social channels of the current account that can publish posts
        (use their id as channel_ids in create_publication). A channel with
        status "reconnect" has to be connected again before it can publish.
        A YouTube channel comes without its name: what YouTube returns
        (channel, links, errors, figures) is not for assistants, in any tool."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        channels = await svc.list_channels(ctx.session, account_id=ctx.account.id)
        return {"channels": [channel_for_outsiders(present_channel(c)) for c in channels]}

    @mcp.tool(name="list_media")
    @requires("read")
    async def list_media(
        kind: str | None = None, page: int = 1
    ) -> dict[str, Any]:
        """Images and videos in the account's media library, newest first
        (use their id as ``{"media_id": id}`` in create_publication)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        try:
            rows = await media_svc.list_assets(
                ctx.session, account_id=ctx.account.id, kind=kind, page=page
            )
        except ChatwootHTTPException as exc:
            raise _as_value_error(exc) from exc
        return {"media": [present_asset(a) for a in rows]}

    @mcp.tool(name="list_publications")
    @requires("read")
    async def list_publications(
        from_: Annotated[str | None, Field(alias="from")] = None,
        to: str | None = None,
        state: str | None = None,
    ) -> dict[str, Any]:
        """List publications by date (scheduled date, ascending), with the
        state and result of each channel."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        try:
            rows = await svc.list_publications(
                ctx.session,
                account_id=ctx.account.id,
                starts_from=_parse_datetime(from_, "from"),
                starts_to=_parse_datetime(to, "to"),
                state=state,
            )
        except ChatwootHTTPException as exc:
            raise _as_value_error(exc) from exc
        shown = await present_publications(ctx.session, rows)
        return {"publications": [publication_for_outsiders(p) for p in shown]}

    @mcp.tool(name="create_publication")
    @requires("write", panel_admin=True)
    async def create_publication(
        channel_ids: list[int],
        content: str | None = None,
        media: list[dict[str, Any]] | None = None,
        scheduled_for: str | None = None,
        settings: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Schedule a post to one or more channels.

        ``media`` is an ordered list; each item is ``{"media_id": id}`` from
        list_media (preferred) or ``{"type": "image"|"video", "url"}`` with a
        public URL. ``settings`` maps a channel id (as a string) to that
        channel's options, e.g. ``{"12": {"post_type": "reels"}}``. Without
        ``scheduled_for`` the post goes out on the next scheduler run
        (within about 5 minutes).

        YouTube takes one video; ``content`` is its description and its options
        are ``title`` (required), ``privacy_status`` ("public", "unlisted" or
        "private", the default), ``tags`` and ``made_for_kids``. From an outside
        assistant, a post with a YouTube channel stays a draft (state "draft"),
        whatever its date, until an account administrator reviews and schedules
        it in AloStudio → Calendario; create the other networks' post apart if
        it shouldn't wait.
        """
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        await ensure_plan_allows_publishing_channels(
            ctx.session, account_id=ctx.account.id, channel_ids=channel_ids
        )
        channels = await svc.channels_by_id(ctx.session, channel_ids=channel_ids)
        waits = _needs_a_person(c.network for c in channels.values())
        per_channel = settings or {}
        try:
            publication = await svc.create_publication(
                ctx.session,
                account_id=ctx.account.id,
                created_by_id=ctx.user.id,
                payload={
                    "content": content,
                    "media": media or [],
                    "scheduled_for": _parse_datetime(
                        scheduled_for, "scheduled_for"
                    ),
                    "draft": waits,
                    "targets": [
                        {
                            "channel_id": channel_id,
                            "settings": per_channel.get(str(channel_id)) or {},
                        }
                        for channel_id in channel_ids
                    ],
                },
            )
        except ChatwootHTTPException as exc:
            raise _as_value_error(exc) from exc
        if waits:
            await svc.ask_for_approval(ctx.session, publication)
        return await _present(publication)

    @mcp.tool(name="get_publishing_analytics")
    @requires("read")
    async def get_publishing_analytics(
        from_: Annotated[str | None, Field(alias="from")] = None,
        to: str | None = None,
        channel_id: int | None = None,
    ) -> dict[str, Any]:
        """Results of published posts in a period (default: last 30 days):
        totals, per-channel figures and follower growth, and the best posts.
        Post figures are refreshed hourly, channel figures daily. YouTube is
        left out: its figures are only in AloStudio → Estadísticas."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        until = _parse_datetime(to, "to") or datetime.now(UTC)
        since = _parse_datetime(from_, "from") or until - timedelta(days=30)
        if until.tzinfo is None:
            until = until.replace(tzinfo=UTC)
        if since.tzinfo is None:
            since = since.replace(tzinfo=UTC)
        try:
            return await analytics.analytics_summary(
                ctx.session,
                account_id=ctx.account.id,
                starts_from=since,
                starts_to=until,
                channel_id=channel_id,
                for_outsiders=True,
            )
        except ChatwootHTTPException as exc:
            raise _as_value_error(exc) from exc

    async def _publication(
        publication_id: int, *, for_update: bool = False
    ) -> Publication:
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        publication = await svc.get_publication(
            ctx.session,
            account_id=ctx.account.id,
            publication_id=publication_id,
            for_update=for_update,
        )
        if publication is None:
            raise ValueError(f"publication {publication_id} not found in this account")
        return publication

    @mcp.tool(name="show_publication")
    @requires("read")
    async def show_publication(publication_id: int) -> dict[str, Any]:
        """One publication with each channel's state, result, link and
        error (if it failed)."""
        return await _present(await _publication(publication_id))

    @mcp.tool(name="update_publication")
    @requires("write", panel_admin=True)
    async def update_publication(
        publication_id: int,
        content: str | None = None,
        media: list[dict[str, Any]] | None = None,
        scheduled_for: str | None = None,
        channel_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Change a draft or scheduled publication: text, media (same shape
        as create_publication), date (ISO 8601) or channels. Fields left out
        stay as they are. A date in the past sends it now. With a YouTube
        channel, an outside assistant's change makes it a draft again, for an
        account administrator to approve."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        publication = await _publication(publication_id, for_update=True)
        if channel_ids is not None:
            await ensure_plan_allows_publishing_channels(
                ctx.session, account_id=ctx.account.id, channel_ids=channel_ids
            )
        else:
            await ensure_plan_allows_publication(
                ctx.session, account_id=ctx.account.id, publication=publication
            )
        payload: dict[str, Any] = {}
        if content is not None:
            payload["content"] = content
        if media is not None:
            payload["media"] = media
        if scheduled_for is not None:
            payload["scheduled_for"] = _parse_datetime(scheduled_for, "scheduled_for")
        if channel_ids is not None:
            # Without settings: the channels that stay keep theirs.
            payload["targets"] = [{"channel_id": cid} for cid in channel_ids]
        if not payload:
            raise ValueError("nothing to update")
        if channel_ids is not None:
            channels = await svc.channels_by_id(ctx.session, channel_ids=channel_ids)
            networks = [c.network for c in channels.values()]
        else:
            networks = [t.network for t in await _targets(publication_id)]
        waits = _needs_a_person(networks)
        if waits:
            payload["draft"] = True
        was_draft = publication.state == PUBLICATION_STATE_DRAFT
        updated = await svc.update_publication(
            ctx.session, publication=publication, payload=payload
        )
        if waits and not was_draft:
            await svc.ask_for_approval(ctx.session, updated)
        await svc.publish_now_if_due(ctx.session, updated)
        return await _present(updated)

    @mcp.tool(name="retry_publication")
    @requires("write", panel_admin=True)
    async def retry_publication(publication_id: int) -> dict[str, Any]:
        """Send again the channels that failed in a publication (the ones
        already published stay). It goes out right away. A video that failed on
        YouTube is sent again by a person, in AloStudio → Calendario."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        publication = await _publication(publication_id, for_update=True)
        await ensure_plan_allows_publication(
            ctx.session, account_id=ctx.account.id, publication=publication
        )
        failed = [t for t in await _targets(publication_id) if t.state == TARGET_STATE_FAILED]
        if _needs_a_person(t.network for t in failed):
            raise ValueError(
                "Un video de YouTube lo vuelve a enviar una persona, en AloStudio → Calendario."
            )
        updated = await svc.retry_publication(ctx.session, publication=publication)
        await svc.publish_now_if_due(ctx.session, updated)
        return await _present(updated)

    @mcp.tool(name="upload_media")
    @requires("write")
    async def upload_media(url: str, filename: str | None = None) -> dict[str, Any]:
        """Copy an image or MP4 video from a public https URL into the
        account's media library, ready for create_publication
        (``{"media_id": id}``). Images are converted to JPG."""
        url = (url or "").strip()
        if not url.startswith("https://"):
            raise ValueError("url must be a public https address")
        file = await _download(url, filename or url.rsplit("/", 1)[-1].split("?", 1)[0] or None)
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        asset = await media_svc.upload_asset(
            ctx.session, account_id=ctx.account.id, file=file, uploaded_by_id=ctx.user.id
        )
        return present_asset(asset)

    @mcp.tool(name="refresh_publication_metrics")
    @requires("write", panel_admin=True)
    async def refresh_publication_metrics(publication_id: int) -> dict[str, Any]:
        """Read the figures of a published post now instead of waiting for
        the hourly refresh (channels read in the last minutes are skipped,
        to save the networks' quota)."""
        ctx = current_mcp_context()
        publication = await _publication(publication_id)
        await analytics.refresh_publication_metrics(
            ctx.session, publication=publication, for_outsiders=True
        )
        return await _present(publication)

    @mcp.tool(name="list_publishing_networks")
    @requires("read")
    async def list_publishing_networks() -> dict[str, Any]:
        """Networks this installation can publish to and whether each is
        configured. Connecting one needs the owner in the browser
        (Publicaciones → Canales)."""
        return {
            "networks": [
                {k: v for k, v in n.items() if k != "fields"}
                for n in connections.connectable_networks()
            ]
        }

    @mcp.tool(name="list_signatures")
    @requires("read")
    async def list_signatures() -> dict[str, Any]:
        """Saved signatures (text added at the end of a post). Copy the text
        into create_publication's content."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        rows = await presets.list_signatures(ctx.session, account_id=ctx.account.id)
        return {"signatures": [present_signature(r) for r in rows]}

    @mcp.tool(name="list_publication_sets")
    @requires("read")
    async def list_publication_sets() -> dict[str, Any]:
        """Saved publication sets: a name with channels, settings and media
        to reuse. Pass their channels and settings to create_publication."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        rows = await presets.list_sets(ctx.session, account_id=ctx.account.id)
        shown = await present_sets(ctx.session, rows)
        return {"sets": [publication_for_outsiders(s) for s in shown]}

    @mcp.tool(name="cancel_publication")
    @requires("write", panel_admin=True)
    async def cancel_publication(publication_id: int) -> dict[str, Any]:
        """Delete a publication that has not gone out (draft, scheduled or failed)."""
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        publication = await svc.get_publication(
            ctx.session, account_id=ctx.account.id, publication_id=publication_id
        )
        if publication is None:
            raise ValueError(
                f"publication {publication_id} not found in this account"
            )
        try:
            await svc.delete_publication(ctx.session, publication=publication)
        except ChatwootHTTPException as exc:
            raise _as_value_error(exc) from exc
        return {"deleted": publication_id}


__all__ = ["register"]
