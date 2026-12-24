"""Complaints: the account's settings, registering one, the list and a review.

Only the AI registers complaints (``register_complaint``, in the chat and in
calls), and only with the customer's full name and the datum the business
asks for. Who sees them: the administrators, and the members of the inbox
the complaint came in through, as with its conversation.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import event, func, or_
from sqlalchemy.orm import Session
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.domains.complaints import identity as ident
from app.domains.complaints.models import (
    ASK_FOR_MAX,
    ASSESSMENT_OFF,
    ASSESSMENT_PENDING,
    DEFAULT_ID_LABEL,
    DETAIL_MAX,
    ID_FIELD_MAX,
    ID_LABEL_MAX,
    ID_MAX,
    IDENTITIES,
    NAME_MAX,
    NOTES_MAX,
    OPEN_STATUSES,
    REQUEST_MAX,
    RULES_MAX,
    STATUSES,
    SUBJECT_MAX,
    VERDICTS,
    VIAS,
    Complaint,
    ComplaintSettings,
    code,
)
from app.domains.contacts.models import Contact
from app.domains.conversations.models import Conversation
from app.domains.conversations.permission import is_administrator
from app.domains.inboxes.models import Inbox, InboxMember

log = logging.getLogger(__name__)

PAGE_SIZE = 25
# The same complaint said twice in a row (the AI retried): one complaint.
REPEAT_WINDOW = timedelta(minutes=30)
# pg_advisory_xact_lock(key, account_id) while numbering.
_NUMBER_LOCK = 72_031
_ATTRIBUTE_KEY = re.compile(r"^[a-zA-Z0-9_]{1,60}$")
_CODE = re.compile(r"^\s*r?-?\s*0*(\d{1,9})\s*$", re.IGNORECASE)


class ComplaintError(ValueError):
    """Back to the AI, which tells the customer what is missing."""


def _unprocessable(code_: str, message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=422, detail={"message": message, "code": f"complaints.{code_}"}
    )


def _now() -> datetime:
    return datetime.now(UTC)


def _clean(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _clean_text(value: Any, limit: int) -> str:
    """Keeps the line breaks of a longer text."""
    lines = [" ".join(line.split()) for line in str(value or "").strip().splitlines()]
    return "\n".join(lines).strip()[:limit]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
async def settings_for(session: AsyncSession, account_id: int) -> ComplaintSettings | None:
    return await session.get(ComplaintSettings, account_id)


async def taking(session: AsyncSession, account_id: int) -> ComplaintSettings | None:
    """The settings when the account's AIs take complaints, else None."""
    row = await settings_for(session, account_id)
    return row if row is not None and row.enabled else None


def id_label(row: ComplaintSettings | None) -> str:
    return (row.id_label if row is not None else None) or DEFAULT_ID_LABEL


def present_settings(row: ComplaintSettings | None) -> dict[str, Any]:
    return {
        "enabled": bool(row and row.enabled),
        "id_label": (row.id_label if row else None) or "",
        "id_field": (row.id_field if row else None) or None,
        "ask_for": (row.ask_for if row else None) or "",
        "rules": (row.rules if row else None) or "",
        "assessment_available": assessment_available(),
    }


def assessment_available() -> bool:
    """The background view needs OpenAI (Ajustes → Instalación)."""
    return bool(get_settings().openai_api_key)


async def _valid_field(session: AsyncSession, account_id: int, field: Any) -> str | None:
    if field in (None, ""):
        return None
    if not isinstance(field, str) or len(field) > ID_FIELD_MAX:
        raise _unprocessable("id_field", "Ese dato de la ficha no existe.")
    if field in (ident.FIELD_EMAIL, ident.FIELD_PHONE):
        return field
    key = field[len(ident.ATTRIBUTE_PREFIX) :] if field.startswith(ident.ATTRIBUTE_PREFIX) else ""
    if not _ATTRIBUTE_KEY.match(key):
        raise _unprocessable("id_field", "Ese dato de la ficha no existe.")
    from app.domains.custom_attributes.models import (
        CUSTOM_ATTR_MODEL_CONTACT,
        CustomAttributeDefinition,
    )

    found = (
        await session.exec(
            select(CustomAttributeDefinition.id).where(
                CustomAttributeDefinition.account_id == account_id,
                CustomAttributeDefinition.attribute_model == CUSTOM_ATTR_MODEL_CONTACT,
                CustomAttributeDefinition.attribute_key == key,
            )
        )
    ).first()
    if found is None:
        raise _unprocessable("id_field", "Ese dato de la ficha no existe.")
    return field


async def save_settings(
    session: AsyncSession, account_id: int, payload: dict[str, Any]
) -> ComplaintSettings:
    row = await settings_for(session, account_id) or ComplaintSettings(account_id=account_id)
    if "enabled" in payload:
        row.enabled = bool(payload["enabled"])
    if "id_label" in payload:
        label = _clean(payload["id_label"], ID_LABEL_MAX + 1)
        if len(label) > ID_LABEL_MAX:
            raise _unprocessable(
                "id_label", f"El dato puede tener hasta {ID_LABEL_MAX} caracteres."
            )
        row.id_label = label or None
    if "id_field" in payload:
        row.id_field = await _valid_field(session, account_id, payload["id_field"])
    for key, limit in (("ask_for", ASK_FOR_MAX), ("rules", RULES_MAX)):
        if key in payload:
            value = _clean_text(payload[key], limit + 1)
            if len(value) > limit:
                raise _unprocessable(key, f"El texto puede tener hasta {limit} caracteres.")
            setattr(row, key, value or None)
    session.add(row)
    await session.flush()
    return row


def complaint_rule(settings: Any, *, spoken: bool, handoff: bool = True) -> str:
    """How the AI takes a complaint (Ajustes → Reclamos), in the chat or in a
    call (``spoken``): who they are first, then what happened, no promises.
    ``handoff`` False: the call can't go to a person now (its rules say so).
    The same for any type of business: what is its own comes in ``settings``."""
    asks = " ".join((settings.ask_for or "").split())
    # A document is digits; a plate or a booking code has letters; a name, neither.
    confirm = (
        " Repetí el dato para confirmarlo: los números de a uno y, si es un código con "
        "letras, letra por letra."
        if spoken
        else ""
    )
    # Who they are comes first, except when waiting for it does harm: a clinic,
    # a gas company or a building's administration get those complaints too.
    if spoken:
        person = unknown = "usá derivar_a_persona como siempre"
        danger = "decile que llame ya a emergencias" + (f" y {person}" if handoff else "")
    else:
        # Handing over ends its turn: what it doesn't put in ``reply``, the
        # customer never reads.
        person = "pasá la conversación a una persona"
        unknown = f"{person} y avisale en reply"
        danger = "usá ya hand_off_to_person y en su reply decile que llame a emergencias"
    # GPT-6 Luna looked it up first, found nothing and handed the customer over
    # while asking who they were (5 of 30 on 2026-12-24).
    wait = (
        "Para eso no busques nada ni lo pases a una persona: esperá su respuesta. Si no los "
        f"sabe o no los quiere dar, {unknown}."
        if handoff
        else "Para eso no busques nada: esperá su respuesta."
    )
    number = (
        "el número del reclamo sin los ceros de adelante (R-0007 es «el reclamo número siete»)"
        if spoken
        else "el número del reclamo"
    )
    return (
        "- Si el cliente quiere hacer un reclamo o se queja de algo que pasó, tomalo vos con "
        "register_complaint. Si es una emergencia o alguien corre peligro, no le pidas datos ni "
        f"lo registres: {danger}. Si no, contestale preguntándole su nombre completo (full_name) "
        f"y el dato con el que el negocio lo reconoce (id_value): {id_label(settings)}. "
        "Preguntáselos aunque ya sepas cómo se llama: sin los dos no se puede tomar el reclamo, "
        f"decíselo con amabilidad. {wait}{confirm}"
        # Asked before registering, not left out: in a call the AI skipped it
        # (2026-12-23, «la fecha en que pasó»).
        + (
            f" Antes de registrarlo, preguntale también: {asks}. Esperá la respuesta y "
            "ponela en el reclamo; si no lo sabe, poné que no lo sabe."
            if asks
            else ""
        )
        + " En el reclamo poné lo que pasó con sus palabras, con las fechas, los lugares, los "
        "nombres y los números que diga. No prometas una solución ni digas si corresponde: lo "
        "decide una persona. Después "
        f"decile {number} y que una persona del equipo lo revisa y lo contacta."
        + (f" Si igual quiere hablar con una persona, {person}." if handoff else "")
    )


# ---------------------------------------------------------------------------
# Registering one (the AI's tool)
# ---------------------------------------------------------------------------
# Chinese, Japanese and Korean names go without a space between the family
# name and the given one: «田中太郎» is a full name.
_UNSPACED_NAME = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]{2,}")
# What the AI writes when the customer didn't give the datum: «no lo sabe»,
# «sin número», «n/a». Not whatever starts that way: «Sin Fronteras» and
# «No Limits» can be the company the business knows them by.
_NOT_GIVEN = re.compile(
    r"\W*(?:no|nada|ningun[oa]?|desconocid[oa]|n/?a|none|unknown"
    r"|(?:no|nao) (?:(?:se|me|lo|la|los|las|o|a) )*"
    r"(?:sabe|se|tiene|tengo|tem|dio|dijo|deu|disse|quiere|quiso|quer|recuerda|recuerdo|lembra"
    r"|aplica|corresponde|disponible|disponivel|(?:especific|inform|indic|proporcion)\w*)\b.*"
    r"|(?:sin|sem) (?:datos?|dados?|numero|codigo|documento"
    r"|(?:identific|especific|inform|indic)\w*)\b.*"
    r"|not (?:provided|given|known|available|applicable|specified|sure)\b.*"
    r")\W*"
)


def _full_name(value: Any) -> str:
    name = _clean(value, NAME_MAX)
    words = [w for w in re.findall(r"[^\W\d_]+", name) if len(w) > 1]
    if len(words) < 2 and not _UNSPACED_NAME.search(name):
        raise ComplaintError(
            "Falta el nombre completo: pedile su nombre y su apellido. Sin eso no se puede "
            "tomar el reclamo."
        )
    return name


def _claimed_id(value: Any, label: str) -> str:
    """The datum as they said it. Each business picks its own, so anything
    goes, however short (apartment 4, member 12), but having said it."""
    said = _clean(value, ID_MAX)
    has_number = any(ch.isdigit() for ch in said)  # «No. 1234» is one
    if not re.search(r"[^\W_]", said) or (
        not has_number and _NOT_GIVEN.fullmatch(ident.fold(said))
    ):
        raise ComplaintError(f"Falta su {label}: pedíselo. Sin eso no se puede tomar el reclamo.")
    return said


async def _next_number(session: AsyncSession, account_id: int) -> int:
    # One at a time per account until the run commits: two calls never
    # take the same number.
    await session.exec(select(func.pg_advisory_xact_lock(_NUMBER_LOCK, account_id)))
    top = (
        await session.exec(
            select(func.max(Complaint.number)).where(Complaint.account_id == account_id)
        )
    ).first()
    return int(top or 0) + 1


async def register(
    session: AsyncSession,
    *,
    conversation: Conversation,
    via: str,
    proved_contact_id: int | None,
    claimed_name: Any,
    claimed_id: Any,
    subject: Any,
    detail: Any,
    request: Any = None,
) -> tuple[Complaint, bool]:
    """The complaint, and whether it is new: the same one said again in this
    conversation a moment later is the one already registered. Raises
    :class:`ComplaintError` with what is missing."""
    account_id = conversation.account_id
    settings = await taking(session, account_id)
    if settings is None:
        raise ComplaintError(
            "El negocio no toma reclamos por acá: pasá la conversación a una persona."
        )
    if via not in VIAS:
        raise ValueError(f"via {via!r}")
    label = id_label(settings)
    name = _full_name(claimed_name)
    said_id = _claimed_id(claimed_id, label)
    about = _clean(subject, SUBJECT_MAX)
    what = _clean_text(detail, DETAIL_MAX)
    if not about or not what:
        raise ComplaintError("Falta qué pasó: contá el reclamo con las palabras del cliente.")
    asks = _clean_text(request, REQUEST_MAX) or None

    repeated = (
        await session.exec(
            select(Complaint)
            .where(
                Complaint.account_id == account_id,
                Complaint.conversation_id == conversation.id,
                col(Complaint.status).in_(OPEN_STATUSES),
                col(Complaint.created_at) >= _now() - REPEAT_WINDOW,
            )
            .order_by(col(Complaint.id).desc())
        )
    ).all()
    for old in repeated:
        if ident.fold(old.subject).strip() == ident.fold(about).strip():
            return old, False

    contact = await session.get(Contact, proved_contact_id) if proved_contact_id else None
    result, comparisons = ident.check(
        contact, claimed_name=name, claimed_id=said_id, id_field=settings.id_field
    )
    complaint = Complaint(
        account_id=account_id,
        number=await _next_number(session, account_id),
        contact_id=conversation.contact_id,
        conversation_id=conversation.id,
        inbox_id=conversation.inbox_id,
        via=via,
        claimed_name=name,
        claimed_id=said_id,
        id_label=label[:ID_LABEL_MAX],
        identity=result,
        identity_detail=comparisons,
        subject=about,
        detail=what,
        request=asks,
        assessment_status=ASSESSMENT_PENDING if assessment_available() else ASSESSMENT_OFF,
    )
    session.add(complaint)
    await session.flush()
    await _notify_team(session, complaint)
    log.info(
        "complaints.registered account=%s complaint=%s via=%s identity=%s",
        account_id,
        complaint.id,
        via,
        result,
    )
    return complaint, True


# ---------------------------------------------------------------------------
# Telling the team (after the commit: the mail and the push read the row)
# ---------------------------------------------------------------------------
_PENDING_KEY = "complaints_after_commit"
_in_flight: set[asyncio.Task[None]] = set()


def _after_commit(session: AsyncSession, item: dict[str, Any]) -> None:
    sync = session.sync_session
    transaction = sync.get_nested_transaction() or sync.get_transaction()
    sync.info.setdefault(_PENDING_KEY, []).append((transaction, item))


def _within(transaction: Any, closed: Any) -> bool:
    while transaction is not None:
        if transaction is closed:
            return True
        transaction = transaction.parent
    return False


@event.listens_for(Session, "after_soft_rollback")
def _drop_rolled_back(session: Session, previous_transaction: Any) -> None:
    pending = session.info.get(_PENDING_KEY)
    if pending:
        session.info[_PENDING_KEY] = [
            (tx, item) for tx, item in pending if not _within(tx, previous_transaction)
        ]


@event.listens_for(Session, "after_commit")
def _announce_committed(session: Session) -> None:
    # Also fired when a savepoint is released (the AI's tools run in one):
    # the outer transaction may still roll back, so wait for it.
    outer = session.get_transaction()
    if outer is not None and outer.is_active:
        return
    pending = session.info.pop(_PENDING_KEY, None)
    if not pending:
        return
    try:
        task = asyncio.get_running_loop().create_task(_announce([item for _, item in pending]))
    except RuntimeError:
        return
    _in_flight.add(task)
    task.add_done_callback(_in_flight.discard)


async def _announce(items: list[dict[str, Any]]) -> None:
    from app.core.realtime import get_broadcaster
    from app.domains.notifications.mailer import enqueue_notification_email
    from app.domains.notifications.push import enqueue_notification_push

    for item in items:
        try:
            for notification_id in item.get("notifications", []):
                await enqueue_notification_email(notification_id)
                await enqueue_notification_push(notification_id)
            live = item.get("live") or []
            if live:
                broadcaster = await get_broadcaster()
                for token, payload in live:
                    await broadcaster.publish([token], "notification.created", payload)
            if item.get("assess"):
                from app.workers.complaints import enqueue_assessment

                await enqueue_assessment(item["assess"])
        except Exception:
            log.exception("complaints.announce_failed")


async def _notify_team(session: AsyncSession, complaint: Complaint) -> None:
    """A notification for the people who see it, live in their bell."""
    from app.domains.calls.service import _audience
    from app.domains.notifications.models import NOTIFICATION_TYPE_COMPLAINT_CREATED
    from app.domains.notifications.presenters import present_notification
    from app.domains.notifications.service import create_notification

    assert complaint.id is not None
    if complaint.inbox_id is not None:
        audience = await _audience(
            session, account_id=complaint.account_id, inbox_id=complaint.inbox_id
        )
    else:
        audience = await _administrators(session, complaint.account_id)
    title = f"{code(complaint.number)} · {complaint.subject}"[:200]
    ids: list[int] = []
    live: list[tuple[str, dict[str, Any]]] = []
    for user_id, token in audience.items():
        notification = await create_notification(
            session,
            account_id=complaint.account_id,
            user_id=user_id,
            notification_type=NOTIFICATION_TYPE_COMPLAINT_CREATED,
            primary_actor_type="Complaint",
            primary_actor_id=complaint.id,
            # The inbox: the live toast shows its network's icon.
            meta={"title": title, "number": complaint.number, "inbox_id": complaint.inbox_id},
        )
        if notification.id is not None:
            ids.append(notification.id)
        if token:
            live.append(
                (
                    token,
                    {
                        "account_id": complaint.account_id,
                        "notification": present_notification(notification),
                    },
                )
            )
    _after_commit(
        session,
        {
            "notifications": ids,
            "live": live,
            "assess": complaint.id if complaint.assessment_status == ASSESSMENT_PENDING else None,
        },
    )


async def _administrators(session: AsyncSession, account_id: int) -> dict[int, str | None]:
    from app.domains.users.models import ACCOUNT_USER_ROLE_ADMINISTRATOR, AccountUser, User

    rows = (
        await session.exec(
            select(User.id, User.pubsub_token)
            .join(AccountUser, AccountUser.user_id == User.id)  # type: ignore[arg-type]
            .where(
                AccountUser.account_id == account_id,
                AccountUser.role == ACCOUNT_USER_ROLE_ADMINISTRATOR,
            )
        )
    ).all()
    return {int(uid): token for uid, token in rows if uid is not None}


# ---------------------------------------------------------------------------
# The list and one complaint
# ---------------------------------------------------------------------------
async def _visible(session: AsyncSession, account_id: int, user_id: int | None) -> list[Any]:
    """Conditions for what this person sees; ``user_id`` None: the whole
    account (an account's MCP token)."""
    conditions: list[Any] = [Complaint.account_id == account_id]
    if user_id is not None and not await is_administrator(
        session, account_id=account_id, user_id=user_id
    ):
        conditions.append(
            col(Complaint.inbox_id).in_(
                select(InboxMember.inbox_id).where(InboxMember.user_id == user_id)
            )
        )
    return conditions


def _filters(
    *,
    status: str | None,
    via: str | None,
    identity: str | None,
    assessment: str | None,
    q: str | None,
    contact_id: int | None,
) -> list[Any]:
    conditions: list[Any] = []
    if status == "open":
        conditions.append(col(Complaint.status).in_(OPEN_STATUSES))
    elif status in STATUSES:
        conditions.append(Complaint.status == status)
    if via in VIAS:
        conditions.append(Complaint.via == via)
    if identity in IDENTITIES:
        conditions.append(Complaint.identity == identity)
    if assessment in VERDICTS:
        conditions.append(Complaint.assessment == assessment)
    elif assessment == "none":
        conditions.append(col(Complaint.assessment).is_(None))
    if contact_id is not None:
        conditions.append(Complaint.contact_id == contact_id)
    words = _clean(q, 120)
    if words:
        number = _CODE.match(words)
        pattern = f"%{words}%"
        options: list[Any] = [
            col(Complaint.claimed_name).ilike(pattern),
            col(Complaint.subject).ilike(pattern),
            col(Complaint.claimed_id).ilike(pattern),
        ]
        if number:
            options.append(Complaint.number == int(number.group(1)))
        conditions.append(or_(*options))
    return conditions


async def list_complaints(
    session: AsyncSession,
    *,
    account_id: int,
    user_id: int | None,
    status: str | None = None,
    via: str | None = None,
    identity: str | None = None,
    assessment: str | None = None,
    q: str | None = None,
    contact_id: int | None = None,
    page: int = 1,
    limit: int = PAGE_SIZE,
) -> tuple[list[Complaint], int, dict[str, int]]:
    """A page of complaints (newest first), how many match, and how many
    this person sees in each status."""
    seen = await _visible(session, account_id, user_id)
    where = [
        *seen,
        *_filters(
            status=status,
            via=via,
            identity=identity,
            assessment=assessment,
            q=q,
            contact_id=contact_id,
        ),
    ]
    total = (await session.exec(select(func.count()).select_from(Complaint).where(*where))).one()
    page = max(1, page)
    rows = list(
        (
            await session.exec(
                select(Complaint)
                .where(*where)
                .order_by(col(Complaint.created_at).desc(), col(Complaint.id).desc())
                .offset((page - 1) * limit)
                .limit(limit)
            )
        ).all()
    )
    by_status = {
        str(s): int(n)
        for s, n in (
            await session.exec(
                select(Complaint.status, func.count()).where(*seen).group_by(Complaint.status)
            )
        ).all()
    }
    return rows, int(total), by_status


async def get_complaint(
    session: AsyncSession, *, account_id: int, user_id: int | None, complaint_id: int
) -> Complaint | None:
    row = (
        await session.exec(
            select(Complaint).where(
                Complaint.id == complaint_id, *await _visible(session, account_id, user_id)
            )
        )
    ).first()
    return row


async def by_number(
    session: AsyncSession, *, account_id: int, user_id: int | None, number: int
) -> Complaint | None:
    return (
        await session.exec(
            select(Complaint).where(
                Complaint.number == number, *await _visible(session, account_id, user_id)
            )
        )
    ).first()


async def review(
    session: AsyncSession, complaint: Complaint, payload: dict[str, Any], *, user_id: int
) -> Complaint:
    """A person's decision: the status, whether the identity is verified,
    and their notes."""
    changed = False
    if "status" in payload:
        status = payload["status"]
        if status not in STATUSES:
            raise _unprocessable("status", "Ese estado no existe.")
        if status != complaint.status:
            complaint.status = status
            complaint.closed_at = None if status in OPEN_STATUSES else _now()
            changed = True
    if "identity_verified" in payload:
        verified = payload["identity_verified"]
        if verified is not None and not isinstance(verified, bool):
            raise _unprocessable("identity_verified", "Tiene que ser sí, no o sin revisar.")
        if verified != complaint.identity_verified:
            complaint.identity_verified = verified
            changed = True
    if "notes" in payload:
        notes = _clean_text(payload["notes"], NOTES_MAX + 1)
        if len(notes) > NOTES_MAX:
            raise _unprocessable("notes", f"Las notas pueden tener hasta {NOTES_MAX} caracteres.")
        if (notes or None) != complaint.notes:
            complaint.notes = notes or None
            changed = True
    if changed:
        complaint.reviewed_by_id = user_id
        complaint.reviewed_at = _now()
        session.add(complaint)
        await session.flush()
    return complaint


async def delete(session: AsyncSession, complaint: Complaint) -> None:
    await session.delete(complaint)
    await session.flush()


# ---------------------------------------------------------------------------
# Presenting
# ---------------------------------------------------------------------------
async def present_many(session: AsyncSession, rows: list[Complaint]) -> list[dict[str, Any]]:
    contact_ids = {r.contact_id for r in rows if r.contact_id is not None}
    conversation_ids = {r.conversation_id for r in rows if r.conversation_id is not None}
    inbox_ids = {r.inbox_id for r in rows if r.inbox_id is not None}
    reviewer_ids = {r.reviewed_by_id for r in rows if r.reviewed_by_id is not None}
    contacts = (
        {
            c.id: c
            for c in (
                await session.exec(select(Contact).where(col(Contact.id).in_(contact_ids)))
            ).all()
        }
        if contact_ids
        else {}
    )
    conversations = (
        {
            cid: display
            for cid, display in (
                await session.exec(
                    select(Conversation.id, Conversation.display_id).where(
                        col(Conversation.id).in_(conversation_ids)
                    )
                )
            ).all()
        }
        if conversation_ids
        else {}
    )
    inboxes = (
        {
            iid: name
            for iid, name in (
                await session.exec(select(Inbox.id, Inbox.name).where(col(Inbox.id).in_(inbox_ids)))
            ).all()
        }
        if inbox_ids
        else {}
    )
    reviewers: dict[int, str] = {}
    if reviewer_ids:
        from app.domains.users.models import User

        reviewers = {
            uid: (name or email or "")
            for uid, name, email in (
                await session.exec(
                    select(User.id, User.name, User.email).where(col(User.id).in_(reviewer_ids))
                )
            ).all()
        }
    return [
        present(
            r,
            contact=contacts.get(r.contact_id) if r.contact_id else None,
            conversation_display_id=conversations.get(r.conversation_id)
            if r.conversation_id
            else None,
            inbox_name=inboxes.get(r.inbox_id) if r.inbox_id else None,
            reviewer_name=reviewers.get(r.reviewed_by_id) if r.reviewed_by_id else None,
        )
        for r in rows
    ]


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def present(
    row: Complaint,
    *,
    contact: Contact | None = None,
    conversation_display_id: int | None = None,
    inbox_name: str | None = None,
    reviewer_name: str | None = None,
) -> dict[str, Any]:
    return {
        "id": row.id,
        "number": row.number,
        "code": code(row.number),
        "via": row.via,
        "status": row.status,
        "claimed_name": row.claimed_name,
        "claimed_id": row.claimed_id,
        "id_label": row.id_label,
        "identity": row.identity,
        "identity_detail": row.identity_detail or {},
        "identity_verified": row.identity_verified,
        "subject": row.subject,
        "detail": row.detail,
        "request": row.request,
        "assessment": row.assessment,
        "assessment_reason": row.assessment_reason,
        "assessment_status": row.assessment_status,
        "notes": row.notes or "",
        "contact": (
            {
                "id": contact.id,
                "name": None if contact.is_unnamed else contact.name,
                "phone_number": contact.phone_number,
                "email": contact.email,
            }
            if contact is not None
            else None
        ),
        "conversation_display_id": conversation_display_id,
        "inbox_id": row.inbox_id,
        "inbox_name": inbox_name,
        "reviewed_by": reviewer_name,
        "reviewed_at": _iso(row.reviewed_at),
        "closed_at": _iso(row.closed_at),
        "created_at": _iso(row.created_at),
    }


__all__ = [
    "PAGE_SIZE",
    "ComplaintError",
    "assessment_available",
    "by_number",
    "complaint_rule",
    "delete",
    "get_complaint",
    "id_label",
    "list_complaints",
    "present",
    "present_many",
    "present_settings",
    "register",
    "review",
    "save_settings",
    "settings_for",
    "taking",
]
