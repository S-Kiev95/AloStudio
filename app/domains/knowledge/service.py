"""The account's knowledge base: upload, read, search (F19).

Upload stores the file in the object store and leaves the document
``pending``; a worker reads it (:func:`process_document`): text by page,
paragraph or row, pieces of ~600 words and, when EmbeddingGemma is set up,
a vector per piece. Text is read by the main worker; images, scans, audio
and video by the media worker (``reader == "media"``: OCR and Whisper, low
priority, one at a time), and a PDF that turns out to have scanned pages
goes over to it. Search is hybrid like the conversation search (F8):
words (Spanish full text, fragments and typos) and meaning, fused by rank.

**Who sees what is decided in the query, before ranking** (:func:`_visible`):

* a customer-facing agent passes the customer it is talking with
  (:meth:`Viewer.for_customer`): documents for every customer, plus the
  ones for that very contact;
* a person (or an agent working for them) passes the user
  (:meth:`Viewer.for_user`): administrators see every document; anyone
  else the ones for the whole team and the ones granted to them or to one
  of their teams.

A piece of another customer's document never reaches a model, so no prompt
can make it say it.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import Float, and_, cast, delete, func, literal, literal_column, or_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.embeddings import (
    TASK_DOCUMENT,
    TASK_QUERY,
    EmbeddingServiceError,
    embed_gemma,
    embed_gemma_one,
    gemma_enabled,
)
from app.core.errors import ChatwootHTTPException
from app.domains.knowledge import extract
from app.domains.knowledge.models import (
    CUSTOMER_SCOPES,
    CUSTOMERS_ALL,
    CUSTOMERS_CONTACT,
    READER_MEDIA,
    READER_TEXT,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_READY,
    TEAM_ALL,
    TEAM_SCOPES,
    TEAM_SOME,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeGrant,
    KnowledgeQuery,
)

log = logging.getLogger(__name__)

MAX_BYTES = 20 * 1024 * 1024
# Audio and video: an hour of a lesson in a phone video is ~100 MB.
MAX_HEARD_BYTES = 100 * 1024 * 1024
MAX_HEARD_SECONDS = 60 * 60
# A document «processing» this long was left by a worker that stopped; the
# media worker takes longer: Whisper runs at ~0.7x real time on the VPS
# (docs/operacion/transcripcion.md), so an hour of audio is ~1.5 hours.
STALE_PROCESSING = timedelta(minutes=20)
STALE_MEDIA = timedelta(minutes=150)
# process_document's answer when the file turned out to be for the media
# worker (a PDF with scanned pages): the caller enqueues it there.
TO_MEDIA = "media"
# The media worker's ear: an audio or video's bytes to ``(start second,
# text)`` pieces and its length in seconds (``app.workers.transcription``).
Hear = Callable[[bytes], Awaitable[tuple[list[tuple[float, str]], float]]]
TITLE_MAX = 255
EMBED_BATCH = 4  # what the embedding service takes at once
SEARCH_LIMIT = 8
# The searches shown for a document in Ajustes.
QUERIES_SHOWN = 50
# How long a search is kept (the owner, 2026-12-05: 12 months); a daily job
# deletes the older ones (:func:`forget_old_queries`).
QUERIES_KEPT = timedelta(days=365)
# What the media worker's reading is called in Gastos (F6): the AI usage
# rows, local and free, with the seconds heard for the plan's cap.
HEARD_PURPOSE = "knowledge_transcription"
OCR_PURPOSE = "knowledge_ocr"
MB = 1024 * 1024
CANDIDATES = 60
# Measured on staging with EmbeddingGemma (2026-12-01), ten questions over
# five documents, short and buried in ~250 words of other text: the right
# document at 0.24-0.36, unrelated questions from 0.354; and a strong match
# drags in a second document at ~0.35. So: at most 0.35, and no farther than
# 0.06 from the best piece. Every question then gets its document or nothing.
MEANING_MAX_DISTANCE = 0.35
MEANING_MARGIN = 0.06
MEANING_WEIGHT = 0.8
RRF_K = 60
TYPO_THRESHOLD = "0.5"
_SPANISH = literal_column("'spanish'::regconfig")


# ---------------------------------------------------------------------------
# Who is asking
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Viewer:
    """Taken from the context (the call, the conversation, the session, the
    token), never from a model's words."""

    account_id: int
    # A customer-facing agent: the customer it talks with (None: unknown).
    customer: bool = False
    contact_id: int | None = None
    # A person of the account.
    user_id: int | None = None
    is_admin: bool = False
    team_ids: tuple[int, ...] = field(default_factory=tuple)

    @classmethod
    def for_customer(cls, account_id: int, contact_id: int | None) -> Viewer:
        return cls(account_id=account_id, customer=True, contact_id=contact_id)

    @classmethod
    async def for_user(cls, session: AsyncSession, account_id: int, user_id: int) -> Viewer:
        from app.domains.conversations.permission import is_administrator
        from app.domains.teams.models import Team, TeamMember

        admin = await is_administrator(session, account_id=account_id, user_id=user_id)
        teams = (
            await session.exec(
                select(TeamMember.team_id)
                .join(Team, Team.id == TeamMember.team_id)  # type: ignore[arg-type]
                .where(TeamMember.user_id == user_id, Team.account_id == account_id)
            )
        ).all()
        return cls(account_id=account_id, user_id=user_id, is_admin=admin, team_ids=tuple(teams))


def _visible(viewer: Viewer) -> list[Any]:
    """The conditions on :class:`KnowledgeDocument` for this viewer."""
    conds: list[Any] = [KnowledgeDocument.account_id == viewer.account_id]
    if viewer.customer:
        mine = (
            and_(
                KnowledgeDocument.customers == CUSTOMERS_CONTACT,
                KnowledgeDocument.contact_id == viewer.contact_id,
            )
            if viewer.contact_id is not None
            else literal(False)
        )
        conds.append(or_(KnowledgeDocument.customers == CUSTOMERS_ALL, mine))
        return conds
    if viewer.is_admin:
        return conds
    if viewer.user_id is None:
        conds.append(literal(False))
        return conds
    granted = select(KnowledgeGrant.document_id).where(
        or_(
            KnowledgeGrant.user_id == viewer.user_id,
            col(KnowledgeGrant.team_id).in_(viewer.team_ids or (-1,)),
        )
    )
    conds.append(
        or_(
            KnowledgeDocument.team == TEAM_ALL,
            and_(KnowledgeDocument.team == TEAM_SOME, col(KnowledgeDocument.id).in_(granted)),
        )
    )
    return conds


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
def _fail(message: str, status: int = 422) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=status, detail={"message": message})


async def _check_audience(
    session: AsyncSession,
    *,
    account_id: int,
    customers: str,
    contact_id: int | None,
    team: str,
    user_ids: list[int],
    team_ids: list[int],
) -> None:
    from app.domains.contacts.models import Contact
    from app.domains.teams.models import Team
    from app.domains.users.models import AccountUser

    if customers not in CUSTOMER_SCOPES:
        raise _fail("Elegí para qué clientes es el documento.")
    if team not in TEAM_SCOPES:
        raise _fail("Elegí qué parte del equipo lo ve.")
    if customers == CUSTOMERS_CONTACT:
        contact = await session.get(Contact, contact_id) if contact_id else None
        if contact is None or contact.account_id != account_id:
            raise _fail("Elegí el cliente del documento.")
    if team == TEAM_SOME:
        if not user_ids and not team_ids:
            raise _fail("Elegí qué usuarios o equipos lo ven.")
        if user_ids:
            found = (
                await session.exec(
                    select(AccountUser.user_id).where(
                        AccountUser.account_id == account_id,
                        col(AccountUser.user_id).in_(user_ids),
                    )
                )
            ).all()
            if set(found) != set(user_ids):
                raise _fail("Alguno de esos usuarios no es de la cuenta.")
        if team_ids:
            found = (
                await session.exec(
                    select(Team.id).where(Team.account_id == account_id, col(Team.id).in_(team_ids))
                )
            ).all()
            if set(found) != set(team_ids):
                raise _fail("Alguno de esos equipos no es de la cuenta.")


async def _set_grants(
    session: AsyncSession, document: KnowledgeDocument, user_ids: list[int], team_ids: list[int]
) -> None:
    await session.exec(delete(KnowledgeGrant).where(KnowledgeGrant.document_id == document.id))  # type: ignore[call-overload]
    if document.team != TEAM_SOME:
        return
    for uid in dict.fromkeys(user_ids):
        session.add(KnowledgeGrant(document_id=document.id, user_id=uid))  # type: ignore[arg-type]
    for tid in dict.fromkeys(team_ids):
        session.add(KnowledgeGrant(document_id=document.id, team_id=tid))  # type: ignore[arg-type]


async def create_document(
    session: AsyncSession,
    *,
    account_id: int,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    title: str | None,
    customers: str,
    contact_id: int | None,
    team: str,
    user_ids: list[int],
    team_ids: list[int],
    uploaded_by_id: int | None,
) -> KnowledgeDocument:
    from app.domains.uploads.service import safe_filename, store_upload_blob

    name = safe_filename(filename or "documento")
    kind = extract.kind_of(name)
    if not data:
        raise _fail("El archivo está vacío.")
    if len(data) > max_bytes(name):
        raise _fail(f"El archivo supera los {max_bytes(name) // (1024 * 1024)} MB.")
    if kind is None:
        raise _fail(
            "Se leen PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), CSV, texto, "
            "Markdown, HTML, imágenes, audios y videos."
        )
    await _check_audience(
        session,
        account_id=account_id,
        customers=customers,
        contact_id=contact_id,
        team=team,
        user_ids=user_ids,
        team_ids=team_ids,
    )
    await _check_plan(session, account_id, size=len(data), heard=kind in extract.HEARD_KINDS)
    stored = await store_upload_blob(
        account_id, filename=name, content_type=content_type, data=data
    )
    document = KnowledgeDocument(
        account_id=account_id,
        title=((title or "").strip() or name.rsplit(".", 1)[0])[:TITLE_MAX],
        filename=name,
        content_type=content_type,
        size_bytes=len(data),
        file_url=stored["file_url"],
        customers=customers,
        contact_id=contact_id if customers == CUSTOMERS_CONTACT else None,
        team=team,
        uploaded_by_id=uploaded_by_id,
        reader=READER_MEDIA if kind in extract.MEDIA_KINDS else READER_TEXT,
    )
    session.add(document)
    await session.flush()
    await _set_grants(session, document, user_ids, team_ids)
    await session.flush()
    return document


async def _stored(session: AsyncSession, account_id: int) -> tuple[int, int]:
    """How many documents the account has and how many bytes they take."""
    count, size = (
        await session.exec(
            select(func.count(), func.coalesce(func.sum(KnowledgeDocument.size_bytes), 0)).where(
                KnowledgeDocument.account_id == account_id
            )
        )
    ).one()
    return int(count), int(size)


async def _heard_this_month(session: AsyncSession, account_id: int) -> int:
    """Seconds of audio and video read this month (Gastos' rows, so a
    document read again counts again and deleting it gives nothing back)."""
    from app.domains.usage.models import KIND_AI, UsageRecord

    now = datetime.now(UTC)
    start = datetime(now.year, now.month, 1, tzinfo=UTC)
    total = (
        await session.exec(
            select(func.coalesce(func.sum(UsageRecord.audio_seconds), 0)).where(
                UsageRecord.account_id == account_id,
                UsageRecord.kind == KIND_AI,
                UsageRecord.category == HEARD_PURPOSE,
                UsageRecord.occurred_at >= start,
            )
        )
    ).one()
    return int(total)


async def _minutes_problem(session: AsyncSession, account_id: int) -> str | None:
    """Why the plan can't read one more audio or video this month, or
    None. A file that starts under the cap is read whole: the cap can be
    passed by one file, never by more."""
    from app.domains.billing.service import plan_knowledge_limits

    minutes = (await plan_knowledge_limits(session, account_id))["minutes"]
    if minutes is None:
        return None
    if minutes == 0:
        return "Tu plan no incluye audios ni videos en la Base de conocimiento."
    if await _heard_this_month(session, account_id) >= minutes * 60:
        return (
            f"Este mes ya se leyeron los {minutes} minutos de audio y video que incluye tu plan. "
            "Se renuevan a principio de mes."
        )
    return None


async def _check_plan(session: AsyncSession, account_id: int, *, size: int, heard: bool) -> None:
    """The plan's caps (multitenant only): documents, megabytes and, for
    an audio or video, the month's minutes."""
    from app.domains.billing.service import plan_knowledge_limits

    limits = await plan_knowledge_limits(session, account_id)
    if limits["documents"] is not None or limits["mb"] is not None:
        count, used = await _stored(session, account_id)
        if limits["documents"] is not None and count >= limits["documents"]:
            raise _fail(
                f"Tu plan permite hasta {limits['documents']} documentos en la Base de conocimiento. "
                "Borrá alguno o pasá a un plan mayor."
            )
        if limits["mb"] is not None and used + size > limits["mb"] * MB:
            raise _fail(
                f"Tu plan permite hasta {limits['mb']} MB en la Base de conocimiento. "
                "Borrá algún documento o pasá a un plan mayor."
            )
    if heard:
        problem = await _minutes_problem(session, account_id)
        if problem:
            raise _fail(problem)


async def usage(session: AsyncSession, account_id: int) -> dict[str, Any]:
    """What the account uses of the knowledge base, with the plan's caps
    (None: no cap)."""
    from app.domains.billing.service import plan_knowledge_limits

    count, used = await _stored(session, account_id)
    seconds = await _heard_this_month(session, account_id)
    return {
        "documents": count,
        "bytes": used,
        "minutes": -(-seconds // 60),
        "limits": await plan_knowledge_limits(session, account_id),
    }


def max_bytes(filename: str | None) -> int:
    """How big a file may be: more for audio and video."""
    return MAX_HEARD_BYTES if extract.kind_of(filename or "") in extract.HEARD_KINDS else MAX_BYTES


async def update_document(
    session: AsyncSession,
    document: KnowledgeDocument,
    *,
    title: str | None,
    customers: str | None,
    contact_id: int | None,
    team: str | None,
    user_ids: list[int] | None,
    team_ids: list[int] | None,
) -> KnowledgeDocument:
    """Rename it or change who sees it (the pieces stay)."""
    customers = customers or document.customers
    team = team or document.team
    if user_ids is None or team_ids is None:
        grants = (await grants_of(session, [document.id]))[document.id]  # type: ignore[index]
        user_ids = grants["user_ids"] if user_ids is None else user_ids
        team_ids = grants["team_ids"] if team_ids is None else team_ids
    if customers == CUSTOMERS_CONTACT and contact_id is None:
        contact_id = document.contact_id
    await _check_audience(
        session,
        account_id=document.account_id,
        customers=customers,
        contact_id=contact_id,
        team=team,
        user_ids=user_ids,
        team_ids=team_ids,
    )
    if title is not None and title.strip():
        document.title = title.strip()[:TITLE_MAX]
    document.customers = customers
    document.contact_id = contact_id if customers == CUSTOMERS_CONTACT else None
    document.team = team
    session.add(document)
    await _set_grants(session, document, user_ids, team_ids)
    await session.flush()
    return document


async def get_document(session: AsyncSession, viewer: Viewer, document_id: int) -> KnowledgeDocument:
    document = (
        await session.exec(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id, *_visible(viewer)
            )
        )
    ).first()
    if document is None:
        raise _fail("No se encontró el documento.", 404)
    return document


async def list_documents(
    session: AsyncSession, viewer: Viewer, *, contact_id: int | None = None
) -> list[KnowledgeDocument]:
    stmt = select(KnowledgeDocument).where(*_visible(viewer))
    if contact_id is not None:
        stmt = stmt.where(KnowledgeDocument.contact_id == contact_id)
    return list((await session.exec(stmt.order_by(col(KnowledgeDocument.id).desc()))).all())


async def grants_of(session: AsyncSession, document_ids: list[Any]) -> dict[int, dict[str, list[int]]]:
    out: dict[int, dict[str, list[int]]] = {
        i: {"user_ids": [], "team_ids": []} for i in document_ids
    }
    if not document_ids:
        return out
    rows = (
        await session.exec(
            select(KnowledgeGrant).where(col(KnowledgeGrant.document_id).in_(document_ids))
        )
    ).all()
    for grant in rows:
        if grant.user_id is not None:
            out[grant.document_id]["user_ids"].append(grant.user_id)
        if grant.team_id is not None:
            out[grant.document_id]["team_ids"].append(grant.team_id)
    return out


async def delete_document(session: AsyncSession, document: KnowledgeDocument) -> str:
    """Delete the row and return the stored file's URL, for
    :func:`delete_files` once the deletion is committed."""
    await session.delete(document)
    await session.flush()
    return document.file_url


async def contact_files(session: AsyncSession, contact_id: int) -> list[str]:
    """The stored files of a contact's documents, taken before the contact
    is deleted (its documents go with it in the database)."""
    return list(
        (
            await session.exec(
                select(KnowledgeDocument.file_url).where(KnowledgeDocument.contact_id == contact_id)
            )
        ).all()
    )


async def delete_files(urls: list[str]) -> None:
    """Remove stored files, after the commit that deleted their rows, so a
    failed commit never leaves a document pointing at nothing. Best effort
    (``media_library.delete_object``): a leftover file costs storage."""
    from app.core.storage import object_url
    from app.domains.media_library.service import delete_object

    prefix = object_url("").rstrip("/") + "/"
    for url in urls:
        if url.startswith(prefix):
            await delete_object(url.removeprefix(prefix))


async def reassign_contact(session: AsyncSession, *, mergee_id: int, base_id: int) -> None:
    """Merging contacts: the documents and searches of the contact that
    goes away become the remaining one's (deleting it would take them)."""
    from sqlalchemy import update

    await session.exec(
        update(KnowledgeDocument)
        .where(KnowledgeDocument.contact_id == mergee_id)  # type: ignore[arg-type]
        .values(contact_id=base_id)
    )
    await session.exec(
        update(KnowledgeQuery)
        .where(KnowledgeQuery.contact_id == mergee_id)  # type: ignore[arg-type]
        .values(contact_id=base_id)
    )


async def queries_of(session: AsyncSession, document: KnowledgeDocument) -> list[KnowledgeQuery]:
    """The latest searches that read from this document."""
    return list(
        (
            await session.exec(
                select(KnowledgeQuery)
                .where(
                    KnowledgeQuery.account_id == document.account_id,
                    col(KnowledgeQuery.document_ids).contains([document.id]),
                )
                .order_by(col(KnowledgeQuery.id).desc())
                .limit(QUERIES_SHOWN)
            )
        ).all()
    )


async def forget_old_queries(session: AsyncSession, *, now: datetime | None = None) -> int:
    """Delete every account's searches older than :data:`QUERIES_KEPT`.
    Returns how many; the commit is the caller's."""
    cutoff = (now or datetime.now(UTC)) - QUERIES_KEPT
    result = await session.exec(
        delete(KnowledgeQuery).where(col(KnowledgeQuery.created_at) < cutoff)
    )
    return result.rowcount or 0


async def document_text(session: AsyncSession, document: KnowledgeDocument) -> list[KnowledgeChunk]:
    return list(
        (
            await session.exec(
                select(KnowledgeChunk)
                .where(KnowledgeChunk.document_id == document.id)
                .order_by(col(KnowledgeChunk.position))
            )
        ).all()
    )


async def reprocess(session: AsyncSession, document: KnowledgeDocument) -> None:
    if extract.kind_of(document.filename) in extract.HEARD_KINDS:
        problem = await _minutes_problem(session, document.account_id)
        if problem:
            raise _fail(problem)
    document.status = STATUS_PENDING
    document.error = None
    session.add(document)
    await session.flush()


# ---------------------------------------------------------------------------
# Reading (the worker)
# ---------------------------------------------------------------------------
async def _download(stored_url: str) -> bytes:
    from app.core.storage import signed_read_url

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.get(signed_read_url(stored_url))
        resp.raise_for_status()
    return resp.content


async def pending_ids(session: AsyncSession, *, limit: int = 5, reader: str = READER_TEXT) -> list[int]:
    """Documents for this reader: the pending ones and, for text, the ones
    left «processing» by a worker that stopped half way (media ones are
    not retried: see :func:`fail_stale_media`)."""
    waiting: Any = KnowledgeDocument.status == STATUS_PENDING
    if reader == READER_TEXT:
        waiting = or_(
            waiting,
            and_(
                KnowledgeDocument.status == STATUS_PROCESSING,
                col(KnowledgeDocument.updated_at) < datetime.now(UTC) - STALE_PROCESSING,
            ),
        )
    return list(
        (
            await session.exec(
                select(KnowledgeDocument.id)
                .where(KnowledgeDocument.reader == reader, waiting)
                .order_by(col(KnowledgeDocument.id))
                .limit(limit)
            )
        ).all()
    )  # type: ignore[arg-type]


CUT_SHORT = (
    "La lectura se cortó: el servidor se reinició o el archivo es demasiado pesado. "
    "Tocá «Volver a leer» para intentarlo de nuevo."
)


async def fail_stale_media(session: AsyncSession) -> int:
    """Media documents left «processing» by a media worker that stopped —
    a restart, or a file too heavy for its memory — fail instead of being
    tried again on their own: the same file would stop it again."""
    stuck = (
        await session.exec(
            select(KnowledgeDocument).where(
                KnowledgeDocument.reader == READER_MEDIA,
                KnowledgeDocument.status == STATUS_PROCESSING,
                col(KnowledgeDocument.updated_at) < datetime.now(UTC) - STALE_MEDIA,
            )
        )
    ).all()
    for document in stuck:
        document.status = STATUS_FAILED
        document.error = CUT_SHORT
        session.add(document)
    if stuck:
        await session.commit()
        log.warning("knowledge.media_cut_short documents=%s", [d.id for d in stuck])
    return len(stuck)


async def mark_unreadable(session: AsyncSession, document_id: int) -> str:
    """After an unexpected error reading it: failed, for a person to try
    again («Volver a leer»)."""
    document = await session.get(KnowledgeDocument, document_id)
    if document is None:
        return "gone"
    return await _failed(
        session, document, "Algo falló al leerlo. Tocá «Volver a leer» para intentarlo de nuevo."
    )


async def process_document(session: AsyncSession, document_id: int, *, hear: Hear | None = None) -> str:
    """Read one pending document into pieces. Returns its new status, or
    :data:`TO_MEDIA` when it goes over to the media worker.

    The main worker reads text; the media worker passes ``hear`` and reads
    images and scans (OCR), audio and video. Each leaves the other's
    documents alone."""
    document = await session.get(KnowledgeDocument, document_id)
    if document is None:
        return "gone"
    if document.status not in (STATUS_PENDING, STATUS_PROCESSING):
        return document.status
    if (document.reader == READER_MEDIA) != (hear is not None):
        return document.status
    heard = hear is not None and extract.kind_of(document.filename) in extract.HEARD_KINDS
    if heard:
        # Queued before the month's minutes ran out, or read again.
        problem = await _minutes_problem(session, document.account_id)
        if problem:
            return await _failed(session, document, problem)
    document.status = STATUS_PROCESSING
    document.updated_at = datetime.now(UTC)
    session.add(document)
    await session.commit()
    note = None
    try:
        data = await _download(document.file_url)
        if hear is None:
            found = await run_in_threadpool(extract.sections, data, document.filename)
        else:
            found, note = await _read_media(document, data, hear)
        pieces = extract.chunks(found)
    except extract.NeedsMedia:
        # A PDF with scanned pages: the media worker reads it with OCR.
        document.reader = READER_MEDIA
        document.status = STATUS_PENDING
        session.add(document)
        await session.commit()
        log.info("knowledge.to_media document=%s", document_id)
        return TO_MEDIA
    except extract.Unreadable as exc:
        return await _failed(session, document, str(exc))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code < 500:
            # The file is not there any more: trying again won't bring it.
            log.warning("knowledge.file_missing document=%s status=%s", document_id, exc.response.status_code)
            return await _failed(session, document, "No se encontró el archivo guardado. Subilo de nuevo.")
        return await _later(session, document, exc)
    except httpx.HTTPError as exc:
        return await _later(session, document, exc)

    vectors = await _vectors(document.title, [p.content for p in pieces])
    await session.exec(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id))  # type: ignore[call-overload]
    for piece, vector in zip(pieces, vectors, strict=True):
        session.add(
            KnowledgeChunk(
                document_id=document.id,  # type: ignore[arg-type]
                account_id=document.account_id,
                position=piece.position,
                content=piece.content,
                source=piece.source,
                embedding=vector,
            )
        )
    document.status = STATUS_READY
    document.error = note
    document.chunks_count = len(pieces)
    document.processed_at = datetime.now(UTC)
    session.add(document)
    if hear is not None:
        await _record_usage(session, document, heard=heard)
    await session.commit()
    log.info("knowledge.ready document=%s chunks=%s", document_id, len(pieces))
    return STATUS_READY


async def _record_usage(session: AsyncSession, document: KnowledgeDocument, *, heard: bool) -> None:
    """One row in Gastos (F6) per read by the media worker: Whisper with
    the seconds heard (the plan's minutes), or the OCR. Local, so free. A
    failure here never undoes the reading."""
    from app.domains.usage.models import KIND_AI, UsageRecord

    when = document.processed_at or datetime.now(UTC)
    try:
        async with session.begin_nested():
            session.add(
                UsageRecord(
                    account_id=document.account_id,
                    kind=KIND_AI,
                    occurred_at=when,
                    category=HEARD_PURPOSE if heard else OCR_PURPOSE,
                    pricing_type="local",
                    model="whisper" if heard else "tesseract",
                    audio_seconds=(document.duration_seconds or 0) if heard else 0,
                    cost=Decimal("0"),
                    currency="USD",
                    source_id=f"knowledge:{document.id}:{int(when.timestamp())}",
                )
            )
    except Exception:
        log.exception("knowledge.usage_record_failed document=%s", document.id)


async def _read_media(
    document: KnowledgeDocument, data: bytes, hear: Hear
) -> tuple[list[extract.Section], str | None]:
    """The media worker's reading: what is said in an audio or video, the
    text in an image, a PDF's scanned pages. Also returns a note for the
    panel when something was left out."""
    kind = extract.kind_of(document.filename)
    if kind in extract.HEARD_KINDS:
        heard, seconds = await hear(data)
        document.duration_seconds = round(seconds)
        found = extract.timed_sections(heard)
        if not found:
            raise extract.Unreadable("No se escucha nada que se pueda pasar a texto.")
        return found, None
    if kind == extract.IMAGE:
        return await run_in_threadpool(extract.read_image, data), None
    if kind == extract.PDF:
        return await run_in_threadpool(extract.read_pdf, data)
    # Anything else reads as text here too.
    return await run_in_threadpool(extract.sections, data, document.filename), None


async def _failed(session: AsyncSession, document: KnowledgeDocument, why: str) -> str:
    document.status = STATUS_FAILED
    document.error = why
    session.add(document)
    await session.commit()
    return STATUS_FAILED


async def _later(session: AsyncSession, document: KnowledgeDocument, exc: Exception) -> str:
    """The object store did not answer: the next run tries again."""
    log.warning("knowledge.download_failed document=%s err=%s", document.id, exc)
    document.status = STATUS_PENDING
    session.add(document)
    await session.commit()
    return STATUS_PENDING


async def embed_missing(session: AsyncSession, *, limit: int = 40) -> int:
    """Vectors for pieces read while the embedding service was down.
    Returns how many got one."""
    if not gemma_enabled():
        return 0
    rows = (
        await session.exec(
            select(KnowledgeChunk, KnowledgeDocument.title)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)  # type: ignore[arg-type]
            .where(
                col(KnowledgeChunk.embedding).is_(None),
                KnowledgeDocument.status == STATUS_READY,
            )
            .order_by(col(KnowledgeChunk.id))
            .limit(limit)
        )
    ).all()
    done = 0
    for start in range(0, len(rows), EMBED_BATCH):
        batch = rows[start : start + EMBED_BATCH]
        try:
            vectors = await embed_gemma(
                [chunk.content for chunk, _ in batch],
                task=TASK_DOCUMENT,
                titles=[title for _, title in batch],
            )
        except EmbeddingServiceError as exc:
            log.warning("knowledge.embed_missing.unavailable err=%s", exc)
            break
        for (chunk, _), vector in zip(batch, vectors, strict=True):
            chunk.embedding = vector
            session.add(chunk)
            done += 1
        await session.commit()
    return done


async def _vectors(title: str, texts: list[str]) -> list[list[float] | None]:
    """A vector per piece, or None for all when the local model is not set
    up or does not answer: the words still find them."""
    if not texts or not gemma_enabled():
        return [None] * len(texts)
    out: list[list[float] | None] = []
    try:
        for start in range(0, len(texts), EMBED_BATCH):
            batch = texts[start : start + EMBED_BATCH]
            out.extend(await embed_gemma(batch, task=TASK_DOCUMENT, titles=[title] * len(batch)))
    except EmbeddingServiceError as exc:
        log.warning("knowledge.embed_failed err=%s", exc)
        return [None] * len(texts)
    return out


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def _norm(expr: Any) -> Any:
    # Byte-identical to the index expression (see the migration).
    return func.alo_search_text(expr)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _base(viewer: Viewer, *extra: Any) -> Any:
    """The pieces this viewer may read: their id (and ``extra`` columns)."""
    return (
        select(KnowledgeChunk.id, *extra)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)  # type: ignore[arg-type]
        .where(KnowledgeDocument.status == STATUS_READY, *_visible(viewer))
    )


_WORD = re.compile(r"\w{2,}")


async def _text_ids(session: AsyncSession, viewer: Viewer, q: str) -> list[int]:
    """Pieces with the words. A question comes as a sentence («¿cuánto
    sale el curso de Excel?»), so any of its words counts and the ones
    with more of them rank first."""
    q_norm = _norm(literal(q))
    text = _norm(KnowledgeChunk.content)
    tsvector = func.to_tsvector(_SPANISH, text)
    words = _WORD.findall(q)
    matches = [text.like(func.concat("%", _norm(literal(_escape_like(q))), "%"))]
    rank: Any = literal(0.0)
    if words:
        any_word = func.to_tsquery(_SPANISH, _norm(literal(" | ".join(words))))
        matches.append(tsvector.op("@@")(any_word))
        rank = func.ts_rank(tsvector, any_word)
    if len(q) >= 4:
        await session.exec(
            select(func.set_config("pg_trgm.word_similarity_threshold", TYPO_THRESHOLD, True))
        )
        matches.append(text.op("%>")(q_norm))
    stmt = (
        _base(viewer)
        .where(or_(*matches))
        .order_by(rank.desc(), cast(func.word_similarity(q_norm, text), Float).desc())
        .limit(CANDIDATES)
    )
    return list((await session.exec(stmt)).all())


async def _meaning_ids(session: AsyncSession, viewer: Viewer, q: str) -> list[int]:
    if len(q) < 4 or not gemma_enabled():
        return []
    try:
        vector = await embed_gemma_one(q, task=TASK_QUERY)
    except EmbeddingServiceError as exc:
        log.warning("knowledge.search.meaning_unavailable err=%s", exc)
        return []
    distance = KnowledgeChunk.embedding.cosine_distance(vector)  # type: ignore[union-attr]
    for name, value in (("hnsw.ef_search", "200"), ("hnsw.iterative_scan", "relaxed_order")):
        await session.exec(select(func.set_config(name, value, True)))
    stmt = (
        _base(viewer, distance)
        .where(col(KnowledgeChunk.embedding).is_not(None), distance <= MEANING_MAX_DISTANCE)
        .order_by(distance)
        .limit(CANDIDATES)
    )
    rows = (await session.exec(stmt)).all()
    if not rows:
        return []
    best = float(rows[0][1])
    return [chunk_id for chunk_id, d in rows if float(d) <= best + MEANING_MARGIN]


def _fuse(text_ids: list[int], meaning_ids: list[int]) -> list[int]:
    scores: dict[int, float] = {}
    for weight, ids in ((1.0, text_ids), (MEANING_WEIGHT, meaning_ids)):
        for rank, chunk_id in enumerate(ids):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (RRF_K + rank + 1)
    return sorted(scores, key=lambda c: scores[c], reverse=True)


async def any_for_customer(session: AsyncSession, account_id: int, contact_id: int | None) -> bool:
    """Whether the agents talking with this customer have anything to search:
    without it they are not offered the tool."""
    found = (
        await session.exec(
            select(KnowledgeDocument.id)
            .where(
                KnowledgeDocument.status == STATUS_READY,
                *_visible(Viewer.for_customer(account_id, contact_id)),
            )
            .limit(1)
        )
    ).first()
    return found is not None


# A model reads a few pieces, each cut short enough that they fit together.
FOR_MODEL_RESULTS = 4
FOR_MODEL_CHARS = 1400


async def search_for_model(
    session: AsyncSession, viewer: Viewer, q: str, *, via: str
) -> dict[str, Any]:
    """What an agent's tool answers: the pieces with their document and
    place, or a note that the documents say nothing about it."""
    found = await search(session, viewer, q, limit=FOR_MODEL_RESULTS, via=via)
    if not found:
        return {"results": [], "note": "Los documentos del negocio no dicen nada sobre eso."}
    return {
        "results": [
            {
                "document": r["title"],
                "where": r["source"],
                "text": r["content"][:FOR_MODEL_CHARS],
            }
            for r in found
        ]
    }


async def search(
    session: AsyncSession,
    viewer: Viewer,
    q: str,
    *,
    limit: int = SEARCH_LIMIT,
    via: str | None = None,
    asked_by: int | None = None,
) -> list[dict[str, Any]]:
    """The best pieces this viewer may read, with their document and where
    in it they are.

    ``via`` (``VIA_*``) keeps the search in :class:`KnowledgeQuery` when it
    found something, with the viewer's customer and ``asked_by`` (or the
    viewer's user): who read which document. The caller commits."""
    q = " ".join((q or "").split())[:300]
    if not q:
        return []
    ids = _fuse(await _text_ids(session, viewer, q), await _meaning_ids(session, viewer, q))[:limit]
    if not ids:
        return []
    rows = (
        await session.exec(
            select(KnowledgeChunk, KnowledgeDocument)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)  # type: ignore[arg-type]
            .where(col(KnowledgeChunk.id).in_(ids))
        )
    ).all()
    by_id = {chunk.id: (chunk, doc) for chunk, doc in rows}
    out = []
    for chunk_id in ids:
        if chunk_id not in by_id:
            continue
        chunk, doc = by_id[chunk_id]
        out.append(
            {
                "chunk_id": chunk.id,
                "document_id": doc.id,
                "title": doc.title,
                "source": chunk.source,
                "content": chunk.content,
            }
        )
    if via is not None and out:
        session.add(
            KnowledgeQuery(
                account_id=viewer.account_id,
                via=via,
                user_id=asked_by if asked_by is not None else viewer.user_id,
                contact_id=viewer.contact_id,
                query=q,
                document_ids=list(dict.fromkeys(r["document_id"] for r in out)),
            )
        )
        await session.flush()
    return out


__all__ = [
    "HEARD_PURPOSE",
    "MAX_BYTES",
    "MAX_HEARD_BYTES",
    "MAX_HEARD_SECONDS",
    "OCR_PURPOSE",
    "QUERIES_KEPT",
    "QUERIES_SHOWN",
    "TO_MEDIA",
    "Hear",
    "Viewer",
    "any_for_customer",
    "contact_files",
    "create_document",
    "delete_document",
    "delete_files",
    "document_text",
    "embed_missing",
    "fail_stale_media",
    "forget_old_queries",
    "get_document",
    "grants_of",
    "list_documents",
    "mark_unreadable",
    "max_bytes",
    "pending_ids",
    "process_document",
    "queries_of",
    "reassign_contact",
    "reprocess",
    "search",
    "search_for_model",
    "update_document",
    "usage",
]
