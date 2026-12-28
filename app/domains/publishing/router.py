"""Publications HTTP endpoints (admin OR agent read; admin-only writes,
like Instagram publishing — posting goes out under the brand).

Route map:
  * ``GET    /api/v1/accounts/{account_id}/publications/channels``
  * ``POST   /api/v1/accounts/{account_id}/publications/channels/connect/{network}``
  * ``DELETE /api/v1/accounts/{account_id}/publications/channels/{channel_id}``
  * ``GET    /api/v1/accounts/{account_id}/publications/networks``
  * ``GET    /api/v1/accounts/{account_id}/publications/signatures`` (+ POST, PATCH/DELETE ``/{id}``)
  * ``GET    /api/v1/accounts/{account_id}/publications/sets`` (+ POST, PATCH/DELETE ``/{id}``)
  * ``GET    /api/v1/accounts/{account_id}/publications/autoposts`` (+ POST, PATCH/DELETE ``/{id}``)
  * ``POST   /api/v1/accounts/{account_id}/publications/autoposts/preview``
  * ``GET    /api/v1/accounts/{account_id}/publications/plugs`` (+ POST, PATCH/DELETE ``/{id}``)
  * ``GET    /api/v1/accounts/{account_id}/publications/plugs/catalog``
  * ``GET    /api/v1/accounts/{account_id}/publications/analytics``
  * ``GET    /api/v1/accounts/{account_id}/publications``
  * ``POST   /api/v1/accounts/{account_id}/publications``
  * ``GET    /api/v1/accounts/{account_id}/publications/{publication_id}``
  * ``PATCH  /api/v1/accounts/{account_id}/publications/{publication_id}``
  * ``DELETE /api/v1/accounts/{account_id}/publications/{publication_id}``
  * ``POST   /api/v1/accounts/{account_id}/publications/{publication_id}/retry``
  * ``POST   /api/v1/accounts/{account_id}/publications/{publication_id}/refresh_metrics``

A publication without a date (or due now) is claimed and enqueued right
away; a future one waits for the scheduler tick.

``GET /api/v1/publishing/oauth/callback`` (the signed ``state`` carries the
account; the session is the browser's, by its cookies) is where networks send
the browser back after the owner authorizes an account.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Path, Query, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.deps import (
    SIGN_IN_FIRST,
    AccountContext,
    account_context,
    require_admin,
    signed_in_as_admin,
)
from app.core.errors import ChatwootHTTPException
from app.core.oauth_state import verify_oauth_state
from app.domains.billing.service import plan_allows_network, plan_upgrade_required
from app.domains.publishing import analytics, autopost, connections, plugs, presets
from app.domains.publishing import service as svc
from app.domains.publishing.models import (
    Publication,
    PublicationSet,
    PublicationTarget,
    PublishingAutopost,
    PublishingChannel,
    PublishingPlug,
    PublishingSignature,
)
from app.domains.publishing.presenters import (
    present_autopost,
    present_channel,
    present_one_publication,
    present_plug,
    present_publications,
    present_sets,
    present_signature,
)
from app.domains.publishing.schemas import (
    AutopostIn,
    AutopostUpdate,
    ChannelConnectIn,
    FeedPreviewIn,
    PlugIn,
    PlugUpdate,
    PublicationCreate,
    PublicationSetIn,
    PublicationSetUpdate,
    PublicationUpdate,
    SignatureIn,
    SignatureUpdate,
)

router = APIRouter(
    prefix="/api/v1/accounts/{account_id}/publications",
    tags=["publications"],
)
callback_router = APIRouter(tags=["publications"])


async def _find_publication(
    session: AsyncSession,
    ctx: AccountContext,
    publication_id: int,
    *,
    for_update: bool = False,
) -> Publication:
    assert ctx.account.id is not None
    row = await svc.get_publication(
        session,
        account_id=ctx.account.id,
        publication_id=publication_id,
        for_update=for_update,
    )
    if row is None:
        raise ChatwootHTTPException(
            status_code=404,
            detail={"error": "Resource could not be found"},
        )
    return row


@router.get("/channels")
async def index_channels(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    channels = await svc.list_channels(session, account_id=ctx.account.id)
    return [present_channel(channel) for channel in channels]


@router.get("/networks")
async def index_networks(
    ctx: Annotated[AccountContext, Depends(account_context)],
) -> list[dict[str, Any]]:
    """Networks whose channels are connected here (not through an inbox)."""
    return connections.connectable_networks()


@router.post("/channels/connect/{network}", status_code=status.HTTP_200_OK)
async def connect_channel(
    network: Annotated[str, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    payload: ChannelConnectIn | None = None,
) -> dict[str, Any]:
    """``{"authorize_url"}`` the owner's browser goes to, for a network that
    authorizes; ``{"channel"}`` already connected, for one that connects by
    form (``{"fields": {...}}`` as ``/networks`` describes)."""
    assert ctx.account.id is not None
    if not await plan_allows_network(session, ctx.account.id, network):
        raise plan_upgrade_required()
    if connections.connects_by_form(network):
        channel = await connections.connect_with_fields(
            session,
            account_id=ctx.account.id,
            network=network,
            values=payload.fields if payload else {},
        )
        return {"channel": present_channel(channel)}
    return {"authorize_url": connections.start_connection(ctx.account.id, network)}


@router.get("/channels/{channel_id}/compose_info")
async def show_channel_compose_info(
    channel_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """What the editor shows about the account before composing for it
    (TikTok: who posts and the privacy options it allows)."""
    channel = await session.get(PublishingChannel, channel_id)
    if channel is None or channel.account_id != ctx.account.id:
        raise _not_found()
    return await connections.compose_info(session, channel=channel)


@router.get("/channels/{channel_id}/expected")
async def show_channel_expected(
    channel_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    kind: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """What a new post of ``kind`` (image, carousel, reel, video) usually
    gets on the channel, and the time of day its posts do best, from its
    own recent history (F18)."""
    from zoneinfo import ZoneInfo

    from app.domains.forecasts.series import account_timezone
    from app.domains.publishing import expected

    channel = await session.get(PublishingChannel, channel_id)
    if channel is None or channel.account_id != ctx.account.id:
        raise _not_found()
    zone = ZoneInfo(await account_timezone(session, ctx.account))
    return await expected.expected(
        session, channel, kind=kind if kind in expected.KINDS else None, zone=zone
    )


@router.delete("/channels/{channel_id}", status_code=status.HTTP_200_OK)
async def delete_channel_endpoint(
    channel_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    channel = await session.get(PublishingChannel, channel_id)
    if channel is None or channel.account_id != ctx.account.id:
        raise ChatwootHTTPException(
            status_code=404,
            detail={"error": "Resource could not be found"},
        )
    await connections.delete_channel(session, channel=channel)
    return {}


def _not_found() -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=404, detail={"error": "Resource could not be found"})


# -- Signatures (agents read; admins write, like publications) --------------
@router.get("/signatures")
async def index_signatures(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    rows = await presets.list_signatures(session, account_id=ctx.account.id)
    return [present_signature(row) for row in rows]


@router.post("/signatures", status_code=status.HTTP_200_OK)
async def create_signature(
    payload: SignatureIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    signature = await presets.save_signature(
        session,
        signature=PublishingSignature(
            account_id=ctx.account.id, content=payload.content, created_by_id=ctx.user.id
        ),
        auto_add=payload.auto_add,
    )
    return present_signature(signature)


@router.patch("/signatures/{signature_id}")
async def update_signature(
    signature_id: Annotated[int, Path()],
    payload: SignatureUpdate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    signature = await presets.get_signature(
        session, account_id=ctx.account.id, signature_id=signature_id
    )
    if signature is None:
        raise _not_found()
    signature = await presets.save_signature(
        session, signature=signature, content=payload.content, auto_add=payload.auto_add
    )
    return present_signature(signature)


@router.delete("/signatures/{signature_id}", status_code=status.HTTP_200_OK)
async def delete_signature_endpoint(
    signature_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    signature = await presets.get_signature(
        session, account_id=ctx.account.id, signature_id=signature_id
    )
    if signature is None:
        raise _not_found()
    await presets.delete_signature(session, signature=signature)
    return {}


# -- Sets ---------------------------------------------------------------------
@router.get("/sets")
async def index_sets(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    rows = await presets.list_sets(session, account_id=ctx.account.id)
    return await present_sets(session, rows)


@router.post("/sets", status_code=status.HTTP_200_OK)
async def create_set(
    payload: PublicationSetIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    publication_set = await presets.save_set(
        session,
        publication_set=PublicationSet(
            account_id=ctx.account.id, name=payload.name, created_by_id=ctx.user.id
        ),
        values=payload.model_dump(),
    )
    return (await present_sets(session, [publication_set]))[0]


@router.patch("/sets/{set_id}")
async def update_set(
    set_id: Annotated[int, Path()],
    payload: PublicationSetUpdate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    publication_set = await presets.get_set(session, account_id=ctx.account.id, set_id=set_id)
    if publication_set is None:
        raise _not_found()
    publication_set = await presets.save_set(
        session,
        publication_set=publication_set,
        values=payload.model_dump(exclude_unset=True),
    )
    return (await present_sets(session, [publication_set]))[0]


@router.delete("/sets/{set_id}", status_code=status.HTTP_200_OK)
async def delete_set_endpoint(
    set_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    publication_set = await presets.get_set(session, account_id=ctx.account.id, set_id=set_id)
    if publication_set is None:
        raise _not_found()
    await presets.delete_set(session, publication_set=publication_set)
    return {}


# -- Auto post (RSS / Atom) ----------------------------------------------------
@router.get("/autoposts")
async def index_autoposts(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    rows = await autopost.list_autoposts(session, account_id=ctx.account.id)
    return [present_autopost(row) for row in rows]


@router.post("/autoposts/preview", status_code=status.HTTP_200_OK)
async def preview_autopost_feed(
    payload: FeedPreviewIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
) -> dict[str, Any]:
    """The feed's newest entries, to check a URL before saving it."""
    items = await autopost.preview_feed(payload.feed_url.strip())
    return {
        "items": [
            {
                "title": i.title,
                "link": i.link,
                "image_url": i.image_url,
                "published_at": i.published_at.isoformat() if i.published_at else None,
            }
            for i in items
        ]
    }


@router.post("/autoposts", status_code=status.HTTP_200_OK)
async def create_autopost(
    payload: AutopostIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    row = await autopost.save_autopost(
        session,
        autopost=PublishingAutopost(
            account_id=ctx.account.id, name=payload.name, feed_url="", created_by_id=ctx.user.id
        ),
        values=payload.model_dump(),
    )
    return present_autopost(row)


@router.patch("/autoposts/{autopost_id}")
async def update_autopost(
    autopost_id: Annotated[int, Path()],
    payload: AutopostUpdate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    row = await autopost.get_autopost(session, account_id=ctx.account.id, autopost_id=autopost_id)
    if row is None:
        raise _not_found()
    row = await autopost.save_autopost(
        session, autopost=row, values=payload.model_dump(exclude_unset=True)
    )
    return present_autopost(row)


@router.delete("/autoposts/{autopost_id}", status_code=status.HTTP_200_OK)
async def delete_autopost_endpoint(
    autopost_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    row = await autopost.get_autopost(session, account_id=ctx.account.id, autopost_id=autopost_id)
    if row is None:
        raise _not_found()
    await autopost.delete_autopost(session, autopost=row)
    return {}


# -- Plugs (automatic actions at N likes) -------------------------------------
@router.get("/plugs/catalog")
async def plugs_catalog(
    ctx: Annotated[AccountContext, Depends(account_context)],
) -> list[dict[str, Any]]:
    """What each network offers: ``[{network, kinds: [{kind, label,
    description, message_max}]}]``."""
    return plugs.catalog()


@router.get("/plugs")
async def index_plugs(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    rows = await plugs.list_plugs(session, account_id=ctx.account.id)
    runs = await plugs.runs_by_plug(session, plug_ids=[p.id for p in rows])  # type: ignore[misc]
    return [present_plug(p, runs.get(p.id, [])) for p in rows]  # type: ignore[arg-type]


@router.post("/plugs", status_code=status.HTTP_200_OK)
async def create_plug(
    payload: PlugIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    plug = await plugs.save_plug(
        session,
        plug=PublishingPlug(
            account_id=ctx.account.id,
            channel_id=payload.channel_id,
            kind=payload.kind,
            likes_threshold=payload.likes_threshold,
            created_by_id=ctx.user.id,
        ),
        values=payload.model_dump(),
    )
    return present_plug(plug, [])


@router.patch("/plugs/{plug_id}")
async def update_plug(
    plug_id: Annotated[int, Path()],
    payload: PlugUpdate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    plug = await plugs.get_plug(session, account_id=ctx.account.id, plug_id=plug_id)
    if plug is None:
        raise _not_found()
    plug = await plugs.save_plug(session, plug=plug, values=payload.model_dump(exclude_unset=True))
    runs = await plugs.runs_by_plug(session, plug_ids=[plug_id])
    return present_plug(plug, runs.get(plug_id, []))


@router.delete("/plugs/{plug_id}", status_code=status.HTTP_200_OK)
async def delete_plug_endpoint(
    plug_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    plug = await plugs.get_plug(session, account_id=ctx.account.id, plug_id=plug_id)
    if plug is None:
        raise _not_found()
    await plugs.delete_plug(session, plug=plug)
    return {}


@router.get("/analytics")
async def publications_analytics(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    channel_id: int | None = None,
) -> dict[str, Any]:
    """Defaults to the last 30 days."""
    assert ctx.account.id is not None
    until = _aware(to) or datetime.now(UTC)
    since = _aware(from_) or until - timedelta(days=30)
    return await analytics.analytics_summary(
        session,
        account_id=ctx.account.id,
        starts_from=since,
        starts_to=until,
        channel_id=channel_id,
    )


@router.get("")
async def index_publications(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    state: str | None = None,
    channel_id: int | None = None,
    page: int = 1,
) -> list[dict[str, Any]]:
    assert ctx.account.id is not None
    rows = await svc.list_publications(
        session,
        account_id=ctx.account.id,
        starts_from=from_,
        starts_to=to,
        state=state,
        channel_id=channel_id,
        page=page,
    )
    return await present_publications(session, rows)


@router.post("", status_code=status.HTTP_200_OK)
async def create_publication_endpoint(
    payload: PublicationCreate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    row = await svc.create_publication(
        session,
        account_id=ctx.account.id,
        payload=payload.model_dump(exclude_unset=True),
        created_by_id=ctx.user.id,
    )
    await svc.publish_now_if_due(session, row)
    return await present_one_publication(session, row)


@router.get("/{publication_id}")
async def show_publication(
    publication_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _find_publication(session, ctx, publication_id)
    return await present_one_publication(session, row)


@router.patch("/{publication_id}")
async def update_publication_endpoint(
    publication_id: Annotated[int, Path()],
    payload: PublicationUpdate,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _find_publication(session, ctx, publication_id, for_update=True)
    updated = await svc.update_publication(
        session,
        publication=row,
        payload=payload.model_dump(exclude_unset=True),
    )
    await svc.publish_now_if_due(session, updated)
    return await present_one_publication(session, updated)


@router.delete("/{publication_id}", status_code=status.HTTP_200_OK)
async def delete_publication_endpoint(
    publication_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _find_publication(session, ctx, publication_id, for_update=True)
    await svc.delete_publication(session, publication=row)
    return {}


@router.post("/{publication_id}/retry", status_code=status.HTTP_200_OK)
async def retry_publication_endpoint(
    publication_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _find_publication(session, ctx, publication_id, for_update=True)
    updated = await svc.retry_publication(session, publication=row)
    await svc.publish_now_if_due(session, updated)
    return await present_one_publication(session, updated)


@router.post("/{publication_id}/refresh_metrics", status_code=status.HTTP_200_OK)
async def refresh_publication_metrics_endpoint(
    publication_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Read the figures of every published channel now, instead of waiting
    for the hourly refresh."""
    row = await _find_publication(session, ctx, publication_id)
    await analytics.refresh_publication_metrics(session, publication=row)
    return await present_one_publication(session, row)


class CommentReplyIn(BaseModel):
    text: str


async def _commentable_target(
    session: AsyncSession, ctx: AccountContext, publication_id: int, target_id: int
) -> tuple[PublicationTarget, Any]:
    """A published target of this publication on a network whose comments
    AloStudio reads, with its adapter."""
    from app.domains.publishing.adapters import adapter_for_network

    row = await _find_publication(session, ctx, publication_id)
    targets = (await svc.targets_by_publication(session, publication_ids=[row.id]))[row.id]
    target = next((t for t in targets if t.id == target_id), None)
    if target is None:
        raise _not_found()
    adapter = adapter_for_network(target.network)
    if adapter is None or not adapter.supports_comments:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Los comentarios de esta red no se ven desde AloStudio."},
        )
    if not target.external_id:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Todavía no se publicó en esta red."},
        )
    return target, adapter


def _comments_or_502(result: Any) -> dict[str, Any]:
    if not result.ok:
        raise ChatwootHTTPException(
            status_code=502, detail={"message": result.error_message or "No se pudo leer la red."}
        )
    return {"comments": result.comments}


@router.get("/{publication_id}/targets/{target_id}/comments")
async def list_target_comments(
    publication_id: Annotated[int, Path()],
    target_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The comments on a published video, read live from the network."""
    target, adapter = await _commentable_target(session, ctx, publication_id, target_id)
    result = await adapter.list_comments(session, target)
    await session.commit()
    return _comments_or_502(result)


@router.post(
    "/{publication_id}/targets/{target_id}/comments/{comment_id}/replies",
    status_code=status.HTTP_200_OK,
)
async def reply_target_comment(
    publication_id: Annotated[int, Path()],
    target_id: Annotated[int, Path()],
    comment_id: Annotated[str, Path(max_length=200)],
    payload: CommentReplyIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Answer a comment as the channel (administrators, like publishing)."""
    target, adapter = await _commentable_target(session, ctx, publication_id, target_id)
    result = await adapter.reply_to_comment(
        session, target, comment_id=comment_id, text=payload.text
    )
    await session.commit()
    return _comments_or_502(result)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


__all__ = ["router"]


def _back_to_publications(account_id: int, **params: str) -> RedirectResponse:
    """303 back to the account's publications screen with the outcome in
    the query string (the network redirected the *browser* here)."""
    base = get_settings().app_base_url.rstrip("/")
    query = urlencode({k: v for k, v in params.items() if v})
    return RedirectResponse(f"{base}/accounts/{account_id}/publications?{query}", status_code=303)


@callback_router.get("/api/v1/publishing/oauth/callback")
async def publishing_oauth_callback(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    code: Annotated[str | None, Query()] = None,
    state: Annotated[str | None, Query()] = None,
    error: Annotated[str | None, Query()] = None,
) -> Response:
    """Where a network sends the browser back. A state we can't verify has
    no account to return to, so it stays a JSON 400."""
    payload: dict[str, Any] = {}
    if state:
        try:
            payload = verify_oauth_state(state)
        except ChatwootHTTPException:
            payload = {}
    network = connections.network_of_state(payload)
    if network is None or not isinstance(payload.get("account_id"), int):
        raise ChatwootHTTPException(
            status_code=400,
            detail={"error": "missing or invalid oauth state"},
        )
    account_id: int = payload["account_id"]
    if not await signed_in_as_admin(request, session, account_id):
        return _back_to_publications(account_id, connect_error=SIGN_IN_FIRST)
    if error or not code:
        return _back_to_publications(
            account_id,
            connect_error="La conexión se canceló antes de autorizar la cuenta.",
        )
    try:
        channel = await connections.complete_connection(
            session, account_id=account_id, network=network, code=code, state=state or ""
        )
    except ChatwootHTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        return _back_to_publications(
            account_id,
            connect_error=str(detail.get("message") or "No se pudo conectar la cuenta."),
        )
    return _back_to_publications(account_id, connected=network, channel=str(channel.id))
