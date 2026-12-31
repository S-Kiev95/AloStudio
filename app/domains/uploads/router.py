"""Attachment upload — pre-signed direct-upload URL (dashboard surface).

``POST /api/v1/accounts/:account_id/uploads`` returns a short-lived
pre-signed PUT URL the client uploads the file to directly (the bytes
never transit our API), plus the stable ``file_url`` to persist as the
attachment's ``external_url`` when the message is created.

The signing itself lives in :mod:`app.domains.uploads.service` so the
public widget surface can reuse it verbatim.
"""

from __future__ import annotations

import asyncio
import mimetypes
from typing import Annotated, Any, Literal

import httpx
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.core.errors import ChatwootHTTPException
from app.core.storage import serve_file, signed_read_url, stored_key
from app.domains.uploads.audio import FORMATS, MAX_BYTES, VoiceNoteError, to_voice_note
from app.domains.uploads.email_assets_router import email_asset_url
from app.domains.uploads.images import (
    ImageConversionError,
    to_instagram_jpeg,
)
from app.domains.uploads.public_router import public_media_url
from app.domains.uploads.service import (
    MAX_UPLOAD_BYTES,
    check_upload_size,
    looks_like_video,
    presign_upload,
    store_upload_blob,
    video_filename,
)

router = APIRouter(
    prefix="/api/v1/accounts/{account_id}/uploads",
    tags=["uploads"],
)


class UploadRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    filename: str | None = None
    content_type: str | None = None


@router.post("")
async def create_upload(
    payload: UploadRequest,
    ctx: Annotated[AccountContext, Depends(account_context)],
) -> dict[str, Any]:
    """Mint a pre-signed PUT URL for an attachment, namespaced under the
    account. Any account member may request one."""
    assert ctx.account.id is not None
    return presign_upload(ctx.account.id, payload.filename)


@router.post("/blob")
async def upload_blob(
    ctx: Annotated[AccountContext, Depends(account_context)],
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    """Server-side upload — the browser POSTs the file through our API and
    we store it. Use this when the object store isn't reachable from the
    browser (internal MinIO); returns ``{key, file_url}``."""
    assert ctx.account.id is not None
    check_upload_size(file, limit=MAX_UPLOAD_BYTES)
    return await store_upload_blob(
        ctx.account.id,
        filename=file.filename,
        content_type=file.content_type,
        data=file,
    )


@router.get("/blob")
async def read_blob(
    url: str,
    request: Request,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """The file uploaded as ``url`` (its ``file_url``), for a page that shows
    it outside a message: the browser may not reach the object store."""
    assert ctx.account.id is not None
    not_found = ChatwootHTTPException(
        status_code=404, detail={"error": "Resource could not be found"}
    )
    if stored_key(url) is None:
        raise not_found
    try:
        response = await serve_file(
            signed_read_url(url, account_id=ctx.account.id),
            part=request.headers.get("range"),
            content_type=mimetypes.guess_type(url)[0],
        )
    except httpx.HTTPError as exc:
        raise not_found from exc
    # The connection goes back to the pool: the file can take minutes.
    await session.commit()
    return response


@router.post("/voice_note")
async def upload_voice_note(
    ctx: Annotated[AccountContext, Depends(account_context)],
    file: Annotated[UploadFile, File()],
    extension: Annotated[Literal["ogg", "m4a"], Form()],
) -> dict[str, Any]:
    """What an agent records in the inbox, converted to what its channel
    takes (``ogg`` for WhatsApp, ``m4a`` for the rest)."""
    assert ctx.account.id is not None
    data = await file.read(MAX_BYTES + 1)
    try:
        if len(data) > MAX_BYTES:
            raise VoiceNoteError("too_big")
        audio = await asyncio.to_thread(to_voice_note, data, extension)
    except VoiceNoteError as exc:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "No pudimos leer la grabación. Probá grabarla de nuevo."},
        ) from exc
    return await store_upload_blob(
        ctx.account.id,
        filename=f"nota-de-voz.{extension}",
        content_type=FORMATS[extension][3],
        data=audio,
    )


@router.post("/instagram_media")
async def upload_instagram_media(
    ctx: Annotated[AccountContext, Depends(account_context)],
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    """Stage media for an Instagram post.

    Meta's Content Publishing API fetches ``image_url`` / ``video_url`` from
    its own side, so the job here is to hand back a signed **public** URL
    rather than the internal object-store one.

    Images are additionally normalised to JPEG — Meta rejects PNG, which is
    what most screenshots and exports are. Video is stored **as-is**: making
    it publishable would mean transcoding (H.264/AAC in MP4), which needs
    ffmpeg. An MP4 straight off a phone or editor already qualifies; anything
    exotic is rejected by Meta at container creation with its own message.

    Returns ``{url, key, kind}`` — ``url`` goes into the post's
    ``source.image_url`` / ``source.video_url``.
    """
    assert ctx.account.id is not None
    check_upload_size(file)

    if looks_like_video(file):
        stored = await store_upload_blob(
            ctx.account.id,
            filename=video_filename(file.filename),
            content_type=file.content_type or "video/mp4",
            data=file,
        )
        return {
            "url": public_media_url(stored["key"]),
            "key": stored["key"],
            "kind": "video",
        }

    try:
        jpeg = await asyncio.to_thread(to_instagram_jpeg, await file.read())
    except ImageConversionError as exc:
        raise ChatwootHTTPException(
            status_code=422,
            detail={
                "message": (
                    "No pudimos leer el archivo. Subí una imagen "
                    "(JPG, PNG, WebP…) o un video MP4."
                )
            },
        ) from exc

    stored = await store_upload_blob(
        ctx.account.id,
        filename="instagram.jpg",
        content_type="image/jpeg",
        data=jpeg,
    )
    return {
        "url": public_media_url(stored["key"]),
        "key": stored["key"],
        "kind": "image",
    }


__all__ = ["router"]


@router.post("/email_asset")
async def upload_email_asset(
    ctx: Annotated[AccountContext, Depends(account_context)],
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    """Store an image for use inside an email template.

    Returns a **permanent** signed URL, unlike every other public link
    here. A message is a copy the recipient keeps and may open a year
    later; a logo behind an expiring link leaves a broken image in every
    letter the organisation ever sent.

    Images only. A mail client will not play a video inline — it would
    arrive as a broken box, so refusing is kinder than storing it.

    Returns ``{url, key}``; ``url`` goes straight into the block's
    ``src``.
    """
    assert ctx.account.id is not None
    if looks_like_video(file):
        raise ChatwootHTTPException(
            status_code=422,
            detail={
                "message": (
                    "Los clientes de correo no reproducen video dentro del "
                    "mensaje. Subí una imagen."
                )
            },
        )

    check_upload_size(file)
    try:
        # Normalised to JPEG for the same reason as the Instagram path:
        # what people upload is usually a PNG screenshot, and every mail
        # client renders JPEG.
        jpeg = await asyncio.to_thread(to_instagram_jpeg, await file.read())
    except ImageConversionError as exc:
        raise ChatwootHTTPException(
            status_code=422,
            detail={
                "message": "No pudimos leer el archivo. Subí una imagen (JPG, PNG, WebP…)."
            },
        ) from exc

    stored = await store_upload_blob(
        ctx.account.id,
        filename="email.jpg",
        content_type="image/jpeg",
        data=jpeg,
    )
    return {"url": email_asset_url(stored["key"]), "key": stored["key"]}
