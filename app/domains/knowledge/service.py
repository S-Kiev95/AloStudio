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
  of their teams;
* an AI bot also passes the bases it searches (``base_ids``, from its
  settings): the documents of the other bases are not there for it.

A piece of another customer's document never reaches a model, so no prompt
can make it say it.
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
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
    CUSTOMERS_NONE,
    READER_MEDIA,
    READER_TEXT,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_READY,
    TEAM_ALL,
    TEAM_SCOPES,
    TEAM_SOME,
    KnowledgeBase,
    KnowledgeBaseGrant,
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
# A piece at a time, from one job at a time: a long one takes a small server
# 10 s, and four in a request ran out its 15 s, so none was ever saved (CTC,
# 2026-12-20). What a run leaves, the next one does two minutes later.
EMBED_SECONDS = 60.0
EMBED_PER_RUN = 10
_embedding = asyncio.Lock()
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
    # Only the documents of these bases (an AI bot's choice); None: all.
    base_ids: tuple[int, ...] | None = None
    # A customer-facing agent whose model may keep what it reads (the voice
    # AI with a free Gemini key): not the documents of one customer.
    shared_only: bool = False

    @classmethod
    def for_customer(
        cls,
        account_id: int,
        contact_id: int | None,
        *,
        base_ids: tuple[int, ...] | None = None,
        shared_only: bool = False,
    ) -> Viewer:
        return cls(
            account_id=account_id,
            customer=True,
            contact_id=contact_id,
            base_ids=base_ids,
            shared_only=shared_only,
        )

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
    if viewer.base_ids is not None:
        conds.append(
            col(KnowledgeDocument.base_id).in_(viewer.base_ids) if viewer.base_ids else literal(False)
        )
    if viewer.customer:
        mine = (
            and_(
                KnowledgeDocument.customers == CUSTOMERS_CONTACT,
                KnowledgeDocument.contact_id == viewer.contact_id,
            )
            if viewer.contact_id is not None and not viewer.shared_only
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


async def _replace_grants(
    session: AsyncSession,
    table: Any,
    owner: str,
    owner_id: Any,
    team: str,
    user_ids: list[int],
    team_ids: list[int],
) -> None:
    """The users and teams of a document (``KnowledgeGrant``, by
    ``document_id``) or of a base (``KnowledgeBaseGrant``, by ``base_id``)."""
    await session.exec(delete(table).where(getattr(table, owner) == owner_id))
    if team != TEAM_SOME:
        return
    for uid in dict.fromkeys(user_ids):
        session.add(table(**{owner: owner_id, "user_id": uid}))
    for tid in dict.fromkeys(team_ids):
        session.add(table(**{owner: owner_id, "team_id": tid}))


async def _set_grants(
    session: AsyncSession, document: KnowledgeDocument, user_ids: list[int], team_ids: list[int]
) -> None:
    await _replace_grants(
        session, KnowledgeGrant, "document_id", document.id, document.team, user_ids, team_ids
    )


async def create_document(
    session: AsyncSession,
    *,
    account_id: int,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    title: str | None,
    customers: str | None,
    contact_id: int | None,
    team: str | None,
    user_ids: list[int] | None,
    team_ids: list[int] | None,
    uploaded_by_id: int | None,
    base_id: int | None = None,
) -> KnowledgeDocument:
    """Upload into a base (None: the account's first, made if it has none).
    What isn't said of who sees it comes from the base."""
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
    base = (
        await get_base(session, account_id, base_id)
        if base_id is not None
        else await default_base(session, account_id)
    )
    if team is None:
        grants = (await base_grants_of(session, [base.id]))[base.id]  # type: ignore[index]
        team, user_ids, team_ids = base.team, grants["user_ids"], grants["team_ids"]
    customers = customers or base.customers
    user_ids, team_ids = user_ids or [], team_ids or []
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
        base_id=base.id,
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
    base_id: int | None = None,
) -> KnowledgeDocument:
    """Rename it, move it to another base or change who sees it (the pieces
    stay)."""
    if base_id is not None and base_id != document.base_id:
        document.base_id = (await get_base(session, document.account_id, base_id)).id  # type: ignore[assignment]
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


async def _grants_by(
    session: AsyncSession, table: Any, owner: str, ids: list[Any]
) -> dict[int, dict[str, list[int]]]:
    out: dict[int, dict[str, list[int]]] = {i: {"user_ids": [], "team_ids": []} for i in ids}
    if not ids:
        return out
    for grant in (await session.exec(select(table).where(getattr(table, owner).in_(ids)))).all():
        mine = out[getattr(grant, owner)]
        if grant.user_id is not None:
            mine["user_ids"].append(grant.user_id)
        if grant.team_id is not None:
            mine["team_ids"].append(grant.team_id)
    return out


async def grants_of(session: AsyncSession, document_ids: list[Any]) -> dict[int, dict[str, list[int]]]:
    return await _grants_by(session, KnowledgeGrant, "document_id", document_ids)


# ---------------------------------------------------------------------------
# Bases
# ---------------------------------------------------------------------------
BASE_NAME_MAX = 120
# An account's first base: the migration's, or the one made on its first
# upload.
DEFAULT_BASE_NAME = "General"
# A base is for every customer or for none; one customer's document is that
# document's choice.
BASE_CUSTOMER_SCOPES = (CUSTOMERS_NONE, CUSTOMERS_ALL)


async def base_grants_of(session: AsyncSession, base_ids: list[Any]) -> dict[int, dict[str, list[int]]]:
    return await _grants_by(session, KnowledgeBaseGrant, "base_id", base_ids)


async def list_bases(session: AsyncSession, viewer: Viewer) -> list[KnowledgeBase]:
    """The account's bases; for someone who is not an administrator, the
    ones with a document they may read."""
    stmt = select(KnowledgeBase).where(KnowledgeBase.account_id == viewer.account_id)
    if not viewer.is_admin:
        readable = select(KnowledgeDocument.base_id).where(*_visible(viewer))
        stmt = stmt.where(col(KnowledgeBase.id).in_(readable))
    return list((await session.exec(stmt.order_by(col(KnowledgeBase.id)))).all())


async def get_base(session: AsyncSession, account_id: int, base_id: int) -> KnowledgeBase:
    base = await session.get(KnowledgeBase, base_id)
    if base is None or base.account_id != account_id:
        raise _fail("No se encontró la base.", 404)
    return base


async def default_base(session: AsyncSession, account_id: int) -> KnowledgeBase:
    """Where a document goes when no base is said (a contact's card, an
    API client): the account's first base, «General» made if it has none."""
    base = (
        await session.exec(
            select(KnowledgeBase)
            .where(KnowledgeBase.account_id == account_id)
            .order_by(col(KnowledgeBase.id))
            .limit(1)
        )
    ).first()
    if base is None:
        base = KnowledgeBase(account_id=account_id, name=DEFAULT_BASE_NAME)
        session.add(base)
        await session.flush()
    return base


async def _check_base(
    session: AsyncSession,
    *,
    account_id: int,
    name: str,
    customers: str,
    team: str,
    user_ids: list[int],
    team_ids: list[int],
    base_id: int | None = None,
) -> str:
    """The name to keep, once the base's choices are checked."""
    name = " ".join((name or "").split())[:BASE_NAME_MAX]
    if not name:
        raise _fail("Poné un nombre a la base.")
    same = select(KnowledgeBase.id).where(
        KnowledgeBase.account_id == account_id, func.lower(KnowledgeBase.name) == name.lower()
    )
    if base_id is not None:
        same = same.where(KnowledgeBase.id != base_id)
    if (await session.exec(same)).first() is not None:
        raise _fail("Ya hay una base con ese nombre.")
    if customers not in BASE_CUSTOMER_SCOPES:
        raise _fail("Elegí si la base es para todos los clientes o para ninguno.")
    await _check_audience(
        session,
        account_id=account_id,
        customers=customers,
        contact_id=None,
        team=team,
        user_ids=user_ids,
        team_ids=team_ids,
    )
    return name


async def create_base(
    session: AsyncSession,
    *,
    account_id: int,
    name: str,
    customers: str,
    team: str,
    user_ids: list[int],
    team_ids: list[int],
) -> KnowledgeBase:
    name = await _check_base(
        session,
        account_id=account_id,
        name=name,
        customers=customers,
        team=team,
        user_ids=user_ids,
        team_ids=team_ids,
    )
    base = KnowledgeBase(account_id=account_id, name=name, customers=customers, team=team)
    session.add(base)
    await session.flush()
    await _replace_grants(session, KnowledgeBaseGrant, "base_id", base.id, team, user_ids, team_ids)
    await session.flush()
    return base


def _audience(customers: str, team: str, user_ids: list[int], team_ids: list[int]) -> tuple[Any, ...]:
    """Who something is for, comparable (the users and teams count only for
    ``some``)."""
    some = team == TEAM_SOME
    return (customers, team, frozenset(user_ids if some else ()), frozenset(team_ids if some else ()))


async def update_base(
    session: AsyncSession,
    base: KnowledgeBase,
    *,
    name: str | None,
    customers: str | None,
    team: str | None,
    user_ids: list[int] | None,
    team_ids: list[int] | None,
) -> int:
    """Rename it or change who its documents are for. A new audience goes to
    every document in it (one customer's document stays that customer's);
    the same one changes none, so a document's own choice survives a
    rename. Returns how many documents it changed."""
    grants = (await base_grants_of(session, [base.id]))[base.id]  # type: ignore[index]
    customers = customers or base.customers
    team = team or base.team
    user_ids = grants["user_ids"] if user_ids is None else user_ids
    team_ids = grants["team_ids"] if team_ids is None else team_ids
    base.name = await _check_base(
        session,
        account_id=base.account_id,
        name=base.name if name is None else name,
        customers=customers,
        team=team,
        user_ids=user_ids,
        team_ids=team_ids,
        base_id=base.id,
    )
    before = _audience(base.customers, base.team, grants["user_ids"], grants["team_ids"])
    after = _audience(customers, team, user_ids, team_ids)
    base.customers, base.team = customers, team
    session.add(base)
    await _replace_grants(session, KnowledgeBaseGrant, "base_id", base.id, team, user_ids, team_ids)
    if after == before:
        await session.flush()
        return 0
    documents = (
        await session.exec(select(KnowledgeDocument).where(KnowledgeDocument.base_id == base.id))
    ).all()
    for document in documents:
        if document.customers != CUSTOMERS_CONTACT:
            document.customers = customers
        document.team = team
        session.add(document)
        await _set_grants(session, document, user_ids, team_ids)
    await session.flush()
    return len(documents)


async def delete_base(session: AsyncSession, base: KnowledgeBase) -> list[str]:
    """Delete the base with its documents; returns their stored files, for
    :func:`delete_files` once the deletion is committed."""
    urls = list(
        (
            await session.exec(
                select(KnowledgeDocument.file_url).where(KnowledgeDocument.base_id == base.id)
            )
        ).all()
    )
    await session.delete(base)
    await session.flush()
    return urls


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


async def embed_missing(session: AsyncSession, *, limit: int = EMBED_PER_RUN) -> int:
    """Vectors for the pieces left without one: the embedding service was
    down, or the document was long. Returns how many got one."""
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
    for chunk, title in rows:
        try:
            chunk.embedding = await _vector(title, chunk.content)
        except EmbeddingServiceError as exc:
            log.warning("knowledge.embed_missing.unavailable err=%s", exc)
            break
        session.add(chunk)
        await session.commit()
        done += 1
    return done


async def _vector(title: str, text: str) -> list[float]:
    async with _embedding:
        found = await embed_gemma([text], task=TASK_DOCUMENT, titles=[title], seconds=EMBED_SECONDS)
    return found[0]


async def _vectors(title: str, texts: list[str]) -> list[list[float] | None]:
    """A vector for each of the first pieces and None for the rest, or for
    all when the local model is not set up or does not answer: the words
    still find them, and :func:`embed_missing` goes on with them."""
    out: list[list[float] | None] = []
    if gemma_enabled():
        try:
            for text in texts[:EMBED_PER_RUN]:
                out.append(await _vector(title, text))
        except EmbeddingServiceError as exc:
            log.warning("knowledge.embed_failed err=%s", exc)
    return out + [None] * (len(texts) - len(out))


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


async def any_for_customer(
    session: AsyncSession,
    account_id: int,
    contact_id: int | None,
    *,
    base_ids: tuple[int, ...] | None = None,
    shared_only: bool = False,
) -> bool:
    """Whether the agents talking with this customer have anything to search
    (in ``base_ids``, an AI bot's bases; ``shared_only``: only documents for
    everyone): without it they are not offered the tool."""
    viewer = Viewer.for_customer(account_id, contact_id, base_ids=base_ids, shared_only=shared_only)
    found = (
        await session.exec(
            select(KnowledgeDocument.id)
            .where(
                KnowledgeDocument.status == STATUS_READY,
                *_visible(viewer),
            )
            .limit(1)
        )
    ).first()
    return found is not None


# A model reads a few pieces, each cut short enough that they fit together.
FOR_MODEL_RESULTS = 4
FOR_MODEL_CHARS = 1400
# What it reads before the first word that matched: the start of the sentence
# or of the row.
_PART_BEFORE = 200


def part_for_model(content: str, q: str, size: int = FOR_MODEL_CHARS) -> str:
    """The stretch of a piece with most of the question's words, the rarer
    in the piece the better. A piece is almost three times longer than what
    the model reads: the price it was found for may be rows below its start."""
    if len(content) <= size:
        return content
    # One character for each one, so the places are the ones in ``content``.
    plain = "".join(unicodedata.normalize("NFD", c)[0].lower()[0] for c in content)
    asked = "".join(unicodedata.normalize("NFD", c)[0].lower()[0] for c in q)
    found: list[tuple[int, str, float]] = []
    for word in dict.fromkeys(_WORD.findall(asked)):
        # Without its ending («cuotas» finds «cuota»); a short word, whole.
        shape = rf"\b{word}\b" if len(word) < 5 else rf"\b{word[: max(4, len(word) - 2)]}"
        places = [m.start() for m in re.finditer(shape, plain)]
        found += [(place, word, 1 / len(places)) for place in places]
    start, best = 0, 0.0
    for place, _, _ in sorted(found):
        at = max(0, place - _PART_BEFORE)
        # The answer comes after the words: they count in the first half.
        score = sum({word: w for p, word, w in found if at <= p < at + size // 2}.values())
        if score > best:
            start, best = min(at, len(content) - size), score
    end = start + size
    if start:
        start = content.find(" ", start, end) + 1 or start
    if end < len(content):
        end = max(content.rfind(" ", start, end), start + 1)
    return ("… " if start else "") + content[start:end] + (" …" if end < len(content) else "")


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
                "text": part_for_model(r["content"], q),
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
                "base_id": doc.base_id,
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
    "base_grants_of",
    "contact_files",
    "create_base",
    "create_document",
    "default_base",
    "delete_base",
    "delete_document",
    "delete_files",
    "document_text",
    "embed_missing",
    "fail_stale_media",
    "forget_old_queries",
    "get_base",
    "get_document",
    "grants_of",
    "list_bases",
    "list_documents",
    "mark_unreadable",
    "max_bytes",
    "part_for_model",
    "pending_ids",
    "process_document",
    "queries_of",
    "reassign_contact",
    "reprocess",
    "search",
    "search_for_model",
    "update_base",
    "update_document",
    "usage",
]
