"""The knowledge base in the panel (F19).

Route map, under ``/api/v1/accounts/{account_id}/knowledge``:

* ``GET    /bases``        — the bases (an administrator: all; anyone
  else: the ones with a document they may read);
* ``POST   /bases``        — make one (administrators): ``{name, customers
  (none/all), team, user_ids, team_ids}``;
* ``PATCH  /bases/{id}``   — rename it or change who its documents are for
  (administrators): a new audience goes to its documents;
* ``DELETE /bases/{id}``   — delete it with its documents (administrators);
* ``GET    ""``            — the documents the user may read (an
  administrator: all), ``?contact_id=`` for one customer's;
* ``POST   ""``            — upload (administrators): multipart ``file``,
  ``title``, ``base_id`` (none: the first base), ``customers``
  (``none``/``all``/``contact``), ``contact_id``, ``team``
  (``all``/``some``/``admins``), ``user_ids`` and ``team_ids`` (comma
  separated); who sees it, when not said, is the base's;
* ``PATCH  /{id}``         — rename, move to another base (``base_id``) or
  change who sees it (administrators);
* ``DELETE /{id}``         — delete it and its pieces (administrators);
* ``POST   /{id}/reprocess`` — read it again (administrators);
* ``GET    /{id}/text``    — the text that was read, piece by piece;
* ``POST   /search``       — ``{q, as_user_id?, as_contact_id?, base_id?}``:
  the best pieces for the user, or (administrators) as another user or as
  a customer — «Probar la búsqueda como…» —, in every base or in one.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.knowledge import service as svc
from app.domains.knowledge.models import (
    READER_MEDIA,
    VIA_PANEL,
    KnowledgeBase,
    KnowledgeChunk,
    KnowledgeDocument,
)

router = APIRouter(prefix="/api/v1/accounts/{account_id}/knowledge", tags=["knowledge"])


def _ids(raw: str | None) -> list[int]:
    out = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part:
            try:
                out.append(int(part))
            except ValueError as exc:
                raise ChatwootHTTPException(
                    status_code=422, detail={"message": "Lista de ids inválida."}
                ) from exc
    return out


def _unix(value: Any) -> int | None:
    return int(value.timestamp()) if value is not None else None


def present(
    document: KnowledgeDocument, grants: dict[str, list[int]], contact_name: str | None = None
) -> dict[str, Any]:
    return {
        "id": document.id,
        "base_id": document.base_id,
        "title": document.title,
        "filename": document.filename,
        "size_bytes": document.size_bytes,
        "status": document.status,
        "error": document.error,
        "customers": document.customers,
        "contact_id": document.contact_id,
        "contact_name": contact_name,
        "team": document.team,
        "user_ids": grants["user_ids"],
        "team_ids": grants["team_ids"],
        "chunks_count": document.chunks_count,
        "duration_seconds": document.duration_seconds,
        "created_at": _unix(document.created_at),
        "processed_at": _unix(document.processed_at),
    }


async def _contact_names(session: AsyncSession, docs: list[KnowledgeDocument]) -> dict[int, str]:
    return await _names_of(session, {d.contact_id for d in docs if d.contact_id is not None})


async def _names_of(session: AsyncSession, ids: set[int]) -> dict[int, str]:
    from sqlmodel import col, select

    from app.domains.contacts.models import Contact

    if not ids:
        return {}
    rows = (await session.exec(select(Contact.id, Contact.name).where(col(Contact.id).in_(ids)))).all()
    return {cid: name or "" for cid, name in rows}


async def _present_one(session: AsyncSession, document: KnowledgeDocument) -> dict[str, Any]:
    grants = await svc.grants_of(session, [document.id])
    names = await _contact_names(session, [document])
    return present(document, grants[document.id], names.get(document.contact_id or 0))  # type: ignore[index]


async def _viewer(session: AsyncSession, ctx: AccountContext) -> svc.Viewer:
    assert ctx.account.id is not None and ctx.user.id is not None
    return await svc.Viewer.for_user(session, ctx.account.id, ctx.user.id)


def present_base(base: KnowledgeBase, grants: dict[str, list[int]]) -> dict[str, Any]:
    return {
        "id": base.id,
        "name": base.name,
        "customers": base.customers,
        "team": base.team,
        "user_ids": grants["user_ids"],
        "team_ids": grants["team_ids"],
    }


async def _present_base(session: AsyncSession, base: KnowledgeBase) -> dict[str, Any]:
    grants = await svc.base_grants_of(session, [base.id])
    return present_base(base, grants[base.id])  # type: ignore[index]


@router.get("/bases")
async def bases(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    rows = await svc.list_bases(session, await _viewer(session, ctx))
    grants = await svc.base_grants_of(session, [b.id for b in rows])
    return {"bases": [present_base(b, grants[b.id]) for b in rows]}  # type: ignore[index]


class BaseBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    customers: str | None = None
    team: str | None = None
    user_ids: list[int] | None = None
    team_ids: list[int] | None = None


@router.post("/bases")
async def create_base(
    body: BaseBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    base = await svc.create_base(
        session,
        account_id=ctx.account.id,
        name=body.name or "",
        customers=body.customers or "none",
        team=body.team or "all",
        user_ids=body.user_ids or [],
        team_ids=body.team_ids or [],
    )
    return await _present_base(session, base)


@router.patch("/bases/{base_id}")
async def update_base(
    base_id: Annotated[int, Path()],
    body: BaseBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    base = await svc.get_base(session, ctx.account.id, base_id)
    changed = await svc.update_base(
        session,
        base,
        name=body.name,
        customers=body.customers,
        team=body.team,
        user_ids=body.user_ids,
        team_ids=body.team_ids,
    )
    return {**await _present_base(session, base), "documents_changed": changed}


@router.delete("/bases/{base_id}")
async def destroy_base(
    base_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    base = await svc.get_base(session, ctx.account.id, base_id)
    urls = await svc.delete_base(session, base)
    # The files go once the rows are gone for good.
    await session.commit()
    await svc.delete_files(urls)
    return {"deleted": base_id, "documents": len(urls)}


@router.get("")
async def index(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    contact_id: int | None = None,
) -> dict[str, Any]:
    docs = await svc.list_documents(session, await _viewer(session, ctx), contact_id=contact_id)
    grants = await svc.grants_of(session, [d.id for d in docs])
    names = await _contact_names(session, docs)
    return {
        "documents": [
            present(d, grants[d.id], names.get(d.contact_id or 0))  # type: ignore[index]
            for d in docs
        ]
    }


@router.get("/usage")
async def usage(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Documents, megabytes and this month's minutes of audio and video,
    with the plan's caps (None: no cap)."""
    assert ctx.account.id is not None
    return await svc.usage(session, ctx.account.id)


@router.post("")
async def upload(
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    base_id: Annotated[int | None, Form()] = None,
    customers: Annotated[str | None, Form()] = None,
    contact_id: Annotated[int | None, Form()] = None,
    team: Annotated[str | None, Form()] = None,
    user_ids: Annotated[str | None, Form()] = None,
    team_ids: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    assert ctx.account.id is not None
    limit = svc.max_bytes(file.filename)
    if file.size is not None and file.size > limit:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": f"El archivo supera los {limit // (1024 * 1024)} MB."},
        )
    document = await svc.create_document(
        session,
        account_id=ctx.account.id,
        filename=file.filename,
        content_type=file.content_type,
        data=await file.read(),
        title=title,
        customers=customers,
        contact_id=contact_id,
        team=team,
        user_ids=_ids(user_ids),
        team_ids=_ids(team_ids),
        uploaded_by_id=ctx.user.id,
        base_id=base_id,
    )
    body = await _present_one(session, document)
    await session.commit()
    from app.workers.knowledge import enqueue_processing

    await enqueue_processing(document.id, media=document.reader == READER_MEDIA)  # type: ignore[arg-type]
    return body


class UpdateBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    base_id: int | None = None
    customers: str | None = None
    contact_id: int | None = None
    team: str | None = None
    user_ids: list[int] | None = None
    team_ids: list[int] | None = None


@router.patch("/{document_id}")
async def update(
    document_id: Annotated[int, Path()],
    body: UpdateBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    document = await svc.get_document(session, await _viewer(session, ctx), document_id)
    await svc.update_document(
        session,
        document,
        title=body.title,
        customers=body.customers,
        contact_id=body.contact_id,
        team=body.team,
        user_ids=body.user_ids,
        team_ids=body.team_ids,
        base_id=body.base_id,
    )
    return await _present_one(session, document)


@router.delete("/{document_id}")
async def destroy(
    document_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    document = await svc.get_document(session, await _viewer(session, ctx), document_id)
    url = await svc.delete_document(session, document)
    # The file goes once the row is gone for good.
    await session.commit()
    await svc.delete_files([url])
    return {"deleted": document_id}


@router.get("/{document_id}/queries")
async def queries(
    document_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Who searched what and got this document (the latest ones)."""
    document = await svc.get_document(session, await _viewer(session, ctx), document_id)
    rows = await svc.queries_of(session, document)
    names = await _names_of(session, {q.contact_id for q in rows if q.contact_id is not None})
    return {
        "queries": [
            {
                "id": q.id,
                "via": q.via,
                "user_id": q.user_id,
                "contact_id": q.contact_id,
                "contact_name": names.get(q.contact_id) if q.contact_id is not None else None,
                "query": q.query,
                "created_at": _unix(q.created_at),
            }
            for q in rows
        ]
    }


@router.post("/{document_id}/reprocess")
async def reprocess(
    document_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    document = await svc.get_document(session, await _viewer(session, ctx), document_id)
    await svc.reprocess(session, document)
    body = await _present_one(session, document)
    await session.commit()
    from app.workers.knowledge import enqueue_processing

    await enqueue_processing(document_id, media=document.reader == READER_MEDIA)
    return body


def _piece(chunk: KnowledgeChunk) -> dict[str, Any]:
    return {"position": chunk.position, "source": chunk.source, "content": chunk.content}


@router.get("/{document_id}/text")
async def text(
    document_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    document = await svc.get_document(session, await _viewer(session, ctx), document_id)
    return {"pieces": [_piece(c) for c in await svc.document_text(session, document)]}


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    q: str
    # «Probar la búsqueda como…» (administrators): another user, or a
    # customer as the agents that talk to customers see them.
    as_user_id: int | None = None
    as_contact_id: int | None = None
    as_any_customer: bool = False
    # Only this base: what a bot that searches it would find.
    base_id: int | None = None


@router.post("/search")
async def search(
    body: SearchBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    assert ctx.account.id is not None
    viewer = await _viewer(session, ctx)
    acting = body.as_user_id is not None or body.as_contact_id is not None or body.as_any_customer
    if acting:
        if not ctx.is_administrator:
            raise ChatwootHTTPException(
                status_code=403, detail={"message": "Solo un administrador prueba como otro."}
            )
        if body.as_contact_id is not None or body.as_any_customer:
            from app.domains.contacts.models import Contact

            if body.as_contact_id is not None:
                contact = await session.get(Contact, body.as_contact_id)
                if contact is None or contact.account_id != ctx.account.id:
                    raise ChatwootHTTPException(
                        status_code=404, detail={"message": "No se encontró el cliente."}
                    )
            viewer = svc.Viewer.for_customer(ctx.account.id, body.as_contact_id)
        else:
            from sqlmodel import select

            from app.domains.users.models import AccountUser

            member = (
                await session.exec(
                    select(AccountUser).where(
                        AccountUser.account_id == ctx.account.id,
                        AccountUser.user_id == body.as_user_id,
                    )
                )
            ).first()
            if member is None:
                raise ChatwootHTTPException(
                    status_code=404, detail={"message": "No se encontró el usuario."}
                )
            viewer = await svc.Viewer.for_user(session, ctx.account.id, body.as_user_id)  # type: ignore[arg-type]
    if body.base_id is not None:
        viewer = replace(viewer, base_ids=(body.base_id,))
    return {
        "results": await svc.search(session, viewer, body.q, via=VIA_PANEL, asked_by=ctx.user.id)
    }
