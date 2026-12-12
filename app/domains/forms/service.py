"""WhatsApp forms (F20): build the Flow, keep it on Meta, send it, read the
answers, report them.

  * A form's questions become Meta's Flow JSON (:func:`flow_json`): one screen
    per page, a field per question. The last screen's button finishes the
    form and sends back every field plus the form's ``key``.
  * Meta keeps it as a Flow of each WhatsApp Business Account it goes out
    from (:func:`ensure_flow`): created the first time, published before it
    reaches a customer. A draft can be looked at first
    (:func:`preview_url`).
  * In a chat it goes as ``content_attributes["whatsapp_form"]``; the sender
    turns it into an interactive ``flow`` message (:func:`interactive_for`).
    In a template, a FLOW button opens it (:func:`template_buttons` resolves
    the form a button names into its Flow).
  * The finished form comes back as an ``nfm_reply`` whose answers carry the
    form's key (:func:`response_from_message`); :func:`record_response`
    keeps it and copies answers to the contact when a question says so.
  * :func:`form_report` counts the option questions and lists every
    submission; :func:`responses_table` is the same list as spreadsheet rows.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import string
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.core.i18n import normalize_locale, t
from app.domains.contacts.models import Contact
from app.domains.conversations.models import Conversation, Message
from app.domains.forms.models import WhatsappForm, WhatsappFormResponse
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, WhatsappChannel

log = logging.getLogger(__name__)

FORM_KEY = "whatsapp_form"
RESPONSE_KEY = "form_response"
# The field of the finished form that names it (a static value of the Flow).
PAYLOAD_KEY = "alostudio_form"
FLOW_JSON_VERSION = "7.3"
FIRST_SCREEN = "PAGE_A"

QUESTION_TYPES = ("text", "long_text", "number", "email", "phone", "date", "choice", "multi")
CHOICE_TYPES = ("choice", "multi")
# Meta's limits: a text field's label takes 20 characters and an option
# group's 30; a longer question goes above the field as text. Up to 20
# options of 30 characters; 50 components per screen.
FIELD_LABEL_MAX = 20
CHOICE_LABEL_MAX = 30
TITLE_MAX = 30
INTRO_MAX = 1000
MESSAGE_MAX = 1024
CTA_MAX = 30
QUESTION_MAX = 300
HELP_MAX = 80
OPTION_MAX = 30
MIN_OPTIONS = 2
MAX_OPTIONS = 20
MAX_QUESTIONS = 30
MAX_PER_PAGE = 20
MAX_PAGES = 10
ANSWER_MAX = 1000
_ATTRIBUTE_RE = re.compile(r"^[a-z0-9_]{1,64}$")


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _letters(index: int) -> str:
    """0 → a, 25 → z, 26 → aa…: field names take letters only."""
    out = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        out = string.ascii_lowercase[rest] + out
    return out


def _text(value: Any, limit: int) -> str | None:
    text = ("" if value is None else str(value)).strip()
    return text[:limit] if text else None


def clean_form(
    *,
    title: str,
    intro: str | None,
    message: str,
    cta: str,
    questions: list[dict[str, Any]],
) -> dict[str, Any]:
    """The form as it will be stored, or 422 saying what to fix."""
    title = (title or "").strip()
    if not title:
        raise _unprocessable("Escribí el título del formulario.")
    if len(title) > TITLE_MAX:
        raise _unprocessable(f"El título puede tener hasta {TITLE_MAX} caracteres.")
    intro = (intro or "").strip() or None
    if intro is not None and len(intro) > INTRO_MAX:
        raise _unprocessable(f"La introducción puede tener hasta {INTRO_MAX} caracteres.")
    message = (message or "").strip()
    if not message:
        raise _unprocessable("Escribí el mensaje que acompaña al formulario en el chat.")
    if len(message) > MESSAGE_MAX:
        raise _unprocessable(f"El mensaje puede tener hasta {MESSAGE_MAX} caracteres.")
    cta = (cta or "").strip()
    if not cta:
        raise _unprocessable("Escribí el texto del botón que abre el formulario.")
    if len(cta) > CTA_MAX:
        raise _unprocessable(f"El texto del botón puede tener hasta {CTA_MAX} caracteres.")
    if not isinstance(questions, list) or not 1 <= len(questions) <= MAX_QUESTIONS:
        raise _unprocessable(f"Poné entre 1 y {MAX_QUESTIONS} preguntas.")

    cleaned: list[dict[str, Any]] = []
    attributes: set[str] = set()
    for i, raw in enumerate(questions, start=1):
        if not isinstance(raw, dict):
            raise _unprocessable(f"La pregunta {i} no es válida.")
        kind = str(raw.get("type") or "")
        if kind not in QUESTION_TYPES:
            raise _unprocessable(f"Elegí el tipo de la pregunta {i}.")
        label = (str(raw.get("label") or "")).strip()
        if not label:
            raise _unprocessable(f"Escribí la pregunta {i}.")
        if len(label) > QUESTION_MAX:
            raise _unprocessable(f"La pregunta {i} puede tener hasta {QUESTION_MAX} caracteres.")
        help_text = (str(raw.get("help") or "")).strip() or None
        if help_text is not None and len(help_text) > HELP_MAX:
            raise _unprocessable(
                f"La aclaración de la pregunta {i} puede tener hasta {HELP_MAX} caracteres."
            )
        options: list[str] | None = None
        if kind in CHOICE_TYPES:
            options = [str(o or "").strip() for o in raw.get("options") or []]
            options = [o for o in options if o]
            if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
                raise _unprocessable(
                    f"La pregunta {i} necesita entre {MIN_OPTIONS} y {MAX_OPTIONS} opciones."
                )
            if len({o.casefold() for o in options}) != len(options):
                raise _unprocessable(f"La pregunta {i} tiene opciones repetidas.")
            if any(len(o) > OPTION_MAX for o in options):
                raise _unprocessable(
                    f"Cada opción de la pregunta {i} puede tener hasta {OPTION_MAX} caracteres."
                )
        attribute = (str(raw.get("contact_attribute") or "")).strip() or None
        if attribute is not None:
            if not _ATTRIBUTE_RE.match(attribute):
                raise _unprocessable(
                    "El atributo del contacto va en minúsculas, sin espacios ni tildes "
                    "(ej.: email_inscripcion)."
                )
            if attribute in attributes:
                raise _unprocessable(f"Dos preguntas guardan en el atributo «{attribute}».")
            attributes.add(attribute)
        cleaned.append(
            {
                "key": f"field_{_letters(i - 1)}",
                "type": kind,
                "label": label,
                "help": help_text,
                "required": bool(raw.get("required")),
                "options": options,
                "contact_attribute": attribute,
                "new_page": bool(raw.get("new_page")) and i > 1,
            }
        )
    pages = _pages(cleaned)
    if len(pages) > MAX_PAGES:
        raise _unprocessable(f"El formulario puede tener hasta {MAX_PAGES} páginas.")
    if any(len(page) > MAX_PER_PAGE for page in pages):
        raise _unprocessable(f"Cada página puede tener hasta {MAX_PER_PAGE} preguntas.")
    return {"title": title, "intro": intro, "message": message, "cta": cta, "questions": cleaned}


def _pages(questions: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    pages: list[list[dict[str, Any]]] = []
    for q in questions:
        if not pages or q.get("new_page"):
            pages.append([])
        pages[-1].append(q)
    return pages


async def create_form(
    session: AsyncSession,
    *,
    account_id: int,
    user_id: int | None,
    title: str,
    intro: str | None,
    message: str,
    cta: str,
    questions: list[dict[str, Any]],
) -> WhatsappForm:
    fields = clean_form(title=title, intro=intro, message=message, cta=cta, questions=questions)
    form = WhatsappForm(
        account_id=account_id,
        key=secrets.token_hex(8),
        user_id=user_id,
        meta_flows={},
        **fields,
    )
    session.add(form)
    await session.flush()
    return form


async def get_form(session: AsyncSession, account_id: int, form_id: int) -> WhatsappForm:
    form = await session.get(WhatsappForm, form_id)
    if form is None or form.account_id != account_id:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    return form


async def response_counts(session: AsyncSession, form_ids: list[int]) -> dict[int, int]:
    if not form_ids:
        return {}
    rows = (
        await session.exec(
            select(WhatsappFormResponse.form_id, func.count())
            .where(col(WhatsappFormResponse.form_id).in_(form_ids))
            .group_by(col(WhatsappFormResponse.form_id))
        )
    ).all()
    return {int(fid): int(n) for fid, n in rows}


async def list_forms(session: AsyncSession, account_id: int) -> list[dict[str, Any]]:
    forms = (
        await session.exec(
            select(WhatsappForm)
            .where(WhatsappForm.account_id == account_id)
            .order_by(col(WhatsappForm.id).desc())
        )
    ).all()
    counts = await response_counts(session, [f.id for f in forms if f.id is not None])
    return [present_form(f, counts.get(f.id or 0, 0)) for f in forms]


def present_form(form: WhatsappForm, responses: int = 0) -> dict[str, Any]:
    return {
        "id": form.id,
        "title": form.title,
        "intro": form.intro,
        "message": form.message,
        "cta": form.cta,
        "questions": [
            {
                "key": q.get("key"),
                "type": q.get("type"),
                "label": q.get("label"),
                "help": q.get("help"),
                "required": bool(q.get("required")),
                "options": q.get("options"),
                "contact_attribute": q.get("contact_attribute"),
                "new_page": bool(q.get("new_page")),
            }
            for q in form.questions or []
            if isinstance(q, dict)
        ],
        "responses": responses,
        "created_at": form.created_at.isoformat() if form.created_at else None,
    }


# ---------------------------------------------------------------------------
# The Flow on Meta
# ---------------------------------------------------------------------------
def _screen_id(index: int) -> str:
    # Screen ids take letters and underscores only.
    return f"PAGE_{string.ascii_uppercase[index]}"


def _fields(question: dict[str, Any], locale: str) -> list[dict[str, Any]]:
    """The question's components: its field, and the question above it as
    text when it doesn't fit in the field's label."""
    kind = str(question.get("type"))
    label = str(question.get("label") or "")
    out: list[dict[str, Any]] = []
    if len(label) > (CHOICE_LABEL_MAX if kind in CHOICE_TYPES else FIELD_LABEL_MAX):
        out.append({"type": "TextBody", "text": label})
        generic = kind if kind in ("choice", "multi", "date") else "text"
        label = t(locale, f"forms.flow.label_{generic}")
    field: dict[str, Any] = {
        "name": question["key"],
        "label": label,
        "required": bool(question.get("required")),
    }
    help_text = question.get("help")
    if kind in CHOICE_TYPES:
        field["type"] = "RadioButtonsGroup" if kind == "choice" else "CheckboxGroup"
        field["data-source"] = [
            {"id": str(i), "title": str(o)} for i, o in enumerate(question.get("options") or [])
        ]
        if help_text:
            field["description"] = help_text
    else:
        if kind == "long_text":
            field["type"] = "TextArea"
        elif kind == "date":
            field["type"] = "DatePicker"
        else:
            field["type"] = "TextInput"
            field["input-type"] = "text" if kind == "text" else kind
        if help_text:
            field["helper-text"] = help_text
    out.append(field)
    return out


def flow_json(form: WhatsappForm, locale: str) -> dict[str, Any]:
    """The form as Meta's Flow JSON. The last page's button finishes it and
    sends back every field (earlier pages by their screen) and the form's
    key; the words of the buttons and of the generic labels are in the
    account's language, since the contact reads them."""
    locale = normalize_locale(locale)
    pages = _pages([q for q in form.questions or [] if isinstance(q, dict)])
    screens: list[dict[str, Any]] = []
    for index, page in enumerate(pages):
        last = index == len(pages) - 1
        children: list[dict[str, Any]] = []
        if index == 0 and form.intro:
            children.append({"type": "TextBody", "text": form.intro})
        for question in page:
            children.extend(_fields(question, locale))
        if last:
            payload: dict[str, Any] = {PAYLOAD_KEY: form.key}
            for page_index, other in enumerate(pages):
                for question in other:
                    payload[question["key"]] = (
                        f"${{form.{question['key']}}}"
                        if page_index == index
                        else f"${{screen.{_screen_id(page_index)}.form.{question['key']}}}"
                    )
            action: dict[str, Any] = {"name": "complete", "payload": payload}
            label = t(locale, "forms.flow.send")
        else:
            action = {
                "name": "navigate",
                "next": {"type": "screen", "name": _screen_id(index + 1)},
                "payload": {},
            }
            label = t(locale, "forms.flow.next")
        children.append({"type": "Footer", "label": label, "on-click-action": action})
        screen: dict[str, Any] = {
            "id": _screen_id(index),
            "title": form.title,
            "layout": {"type": "SingleColumnLayout", "children": children},
        }
        if last:
            screen["terminal"] = True
            screen["success"] = True
        screens.append(screen)
    return {"version": FLOW_JSON_VERSION, "screens": screens}


def _meta_message(exc: ChatwootHTTPException) -> str:
    detail: dict[str, Any] = exc.detail if isinstance(exc.detail, dict) else {}
    return str(detail.get("message") or "Meta rechazó el pedido.").rstrip(".")


async def ensure_flow(
    session: AsyncSession, *, form: WhatsappForm, channel: WhatsappChannel, publish: bool
) -> str:
    """The id of the form's Flow on the channel's WhatsApp Business Account:
    created the first time, and published when ``publish`` (a customer can
    only open a published one). 422 with Meta's reason when it refuses.

    Each step Meta takes is committed at once: a later failure (Meta
    refusing the template the button goes in, say) can't roll it back, so a
    retry reuses the Flow instead of making another. The form's row is
    locked until then, so two first sends at once make one Flow."""
    from app.domains.accounts.models import Account
    from app.domains.whatsapp.templates import _graph_call, _waba

    waba, _ = _waba(channel)
    await session.refresh(form, ["meta_flows"], with_for_update=True)
    entry = (form.meta_flows or {}).get(waba)
    if not isinstance(entry, dict):
        account = await session.get(Account, form.account_id)
        locale = account.locale_code if account is not None else "es"
        body = await _graph_call(
            channel,
            "POST",
            f"{waba}/flows",
            json={
                # Unique on the account; it names the form in WhatsApp Manager.
                "name": f"{form.title} · AloStudio {secrets.token_hex(3)}",
                "categories": ["SURVEY"],
                "flow_json": json.dumps(flow_json(form, locale), ensure_ascii=False),
            },
        )
        flow_id = str(body.get("id") or "")
        errors = [e for e in body.get("validation_errors") or [] if isinstance(e, dict)]
        if not flow_id:
            raise _unprocessable("Meta no creó el formulario. Probá de nuevo en un rato.")
        if errors:
            log.warning(
                "forms.flow.invalid form_id=%s flow_id=%s errors=%s",
                form.id,
                flow_id,
                json.dumps(errors)[:500],
            )
            try:
                await _graph_call(channel, "DELETE", flow_id)
            except ChatwootHTTPException:
                log.warning("forms.flow.delete_failed flow_id=%s", flow_id)
            raise _unprocessable(
                "Meta no aceptó el formulario: "
                f"{str(errors[0].get('message') or 'tiene errores').rstrip('.')}."
            )
        entry = {"id": flow_id, "status": "DRAFT"}
        await _keep_flow(session, form, waba, entry)
    if publish and entry.get("status") != "PUBLISHED":
        try:
            await _graph_call(channel, "POST", f"{entry['id']}/publish")
        except ChatwootHTTPException as exc:
            raise _unprocessable(
                f"Meta no dejó publicar el formulario: {_meta_message(exc)}. Meta publica "
                "formularios de negocios verificados; mientras tanto podés verlo con la "
                "vista previa."
            ) from exc
        entry = {**entry, "status": "PUBLISHED"}
        await _keep_flow(session, form, waba, entry)
    return str(entry["id"])


async def _keep_flow(
    session: AsyncSession, form: WhatsappForm, waba: str, entry: dict[str, Any] | None
) -> None:
    """Store the form's Flow on ``waba`` (``None`` drops it) and commit."""
    flows = dict(form.meta_flows or {})
    if entry is None:
        flows.pop(waba, None)
    else:
        flows[waba] = entry
    form.meta_flows = flows
    session.add(form)
    await session.commit()


async def preview_url(
    session: AsyncSession, *, form: WhatsappForm, channel: WhatsappChannel
) -> str:
    """Meta's web preview of the form (a public link that lasts 30 days):
    how WhatsApp shows it, without sending it to anyone."""
    from app.domains.whatsapp.templates import _graph_call

    flow_id = await ensure_flow(session, form=form, channel=channel, publish=False)
    body = await _graph_call(
        channel, "GET", flow_id, params={"fields": "preview.invalidate(false)"}
    )
    preview = body.get("preview")
    url = preview.get("preview_url") if isinstance(preview, dict) else None
    if not url:
        raise _unprocessable("Meta no dio la vista previa. Probá de nuevo en un rato.")
    return str(url)


async def _flows_on_meta(
    session: AsyncSession, form: WhatsappForm
) -> list[tuple[str, dict[str, Any], WhatsappChannel]]:
    """``(waba, flow, channel)`` for each Flow of the form whose WhatsApp
    account is still one of this account's inboxes."""
    table = WhatsappChannel.__table__  # type: ignore[attr-defined]
    out: list[tuple[str, dict[str, Any], WhatsappChannel]] = []
    for waba, entry in (form.meta_flows or {}).items():
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        channel = (
            await session.exec(
                select(WhatsappChannel).where(
                    WhatsappChannel.account_id == form.account_id,
                    WhatsappChannel.provider == WHATSAPP_PROVIDER_CLOUD,
                    table.c.provider_config["business_account_id"].astext == str(waba),
                )
            )
        ).first()
        if channel is not None:
            out.append((str(waba), entry, channel))
    return out


def _opens(template: Any, flow_id: str) -> bool:
    """A FLOW button of the (cached) template opens the Flow."""
    if not isinstance(template, dict):
        return False
    return any(
        isinstance(button, dict)
        and str(button.get("type", "")).upper() == "FLOW"
        and str(button.get("flow_id")) == flow_id
        for comp in template.get("components") or []
        if isinstance(comp, dict) and str(comp.get("type", "")).upper() == "BUTTONS"
        for button in comp.get("buttons") or []
    )


async def _deprecated(channel: WhatsappChannel, flow_id: str) -> bool:
    """Meta already has the Flow deprecated (by hand, in WhatsApp Manager)."""
    from app.domains.whatsapp.templates import _graph_call

    try:
        body = await _graph_call(channel, "GET", flow_id, params={"fields": "status"})
    except ChatwootHTTPException:
        return False
    return body.get("status") == "DEPRECATED"


async def retire_flows(session: AsyncSession, form: WhatsappForm) -> None:
    """Before the form is deleted: its drafts go away and its published
    Flows are deprecated (nobody can open them any more), on every account
    it went out from; each one retired is dropped from the form and
    committed at once. 422, keeping the form, while a template's button
    opens it, or when Meta won't deprecate a published one: it would stay
    open, and what people send would have no form to go to."""
    from app.domains.whatsapp.templates import _graph_call

    flows = await _flows_on_meta(session, form)
    for _, entry, channel in flows:
        for template in channel.message_templates or []:
            if _opens(template, str(entry["id"])):
                raise _unprocessable(
                    f"La plantilla «{template.get('name')}» tiene un botón que abre este "
                    "formulario: borrala o cambiale el botón antes de borrar el formulario."
                )
    for waba, entry, channel in flows:
        flow_id = str(entry["id"])
        try:
            if entry.get("status") == "PUBLISHED":
                await _graph_call(channel, "POST", f"{flow_id}/deprecate")
            else:
                await _graph_call(channel, "DELETE", flow_id)
        except ChatwootHTTPException as exc:
            # _graph_call turns every failure (Meta's refusal, no answer) into this.
            log.warning("forms.flow.retire_failed form_id=%s flow_id=%s", form.id, flow_id)
            # A draft nobody can open may stay behind; a published one may not.
            if entry.get("status") == "PUBLISHED" and not await _deprecated(channel, flow_id):
                raise _unprocessable(
                    f"Meta no dejó retirar el formulario: {_meta_message(exc)}. Mientras "
                    "siga abierto en WhatsApp no lo borramos, para no perder lo que manden. "
                    "Probá de nuevo en un rato."
                ) from exc
        await _keep_flow(session, form, waba, None)


async def template_buttons(
    session: AsyncSession, *, channel: WhatsappChannel, components: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """A template's components with each FLOW button that names a form
    (``form_id``) pointing at that form's published Flow. Buttons that
    already carry a ``flow_id`` stay as they are."""
    out: list[dict[str, Any]] = []
    for comp in components:
        if not (isinstance(comp, dict) and str(comp.get("type", "")).upper() == "BUTTONS"):
            out.append(comp)
            continue
        buttons: list[Any] = []
        for button in comp.get("buttons") or []:
            is_flow = isinstance(button, dict) and str(button.get("type", "")).upper() == "FLOW"
            if is_flow and button.get("form_id") is not None:
                try:
                    form_id = int(button["form_id"])
                except (TypeError, ValueError) as exc:
                    raise _unprocessable("El formulario del botón no es válido.") from exc
                form = await session.get(WhatsappForm, form_id)
                if form is None or form.account_id != channel.account_id:
                    raise _unprocessable("El formulario del botón ya no existe.")
                flow_id = await ensure_flow(session, form=form, channel=channel, publish=True)
                buttons.append(
                    {
                        "type": "FLOW",
                        "text": str(button.get("text") or form.cta),
                        "flow_id": flow_id,
                        "flow_action": "navigate",
                        "navigate_screen": FIRST_SCREEN,
                    }
                )
            elif is_flow:
                # As Meta lists it, but with the action in the lower case it
                # takes when the template is sent (it lists ``NAVIGATE``).
                action = str(button.get("flow_action") or "navigate").lower()
                buttons.append({**button, "flow_action": action})
            else:
                buttons.append(button)
        out.append({**comp, "buttons": buttons})
    return out


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------
def form_message(form: WhatsappForm, flow_id: str) -> tuple[str, dict[str, Any]]:
    """``(content, content_attributes)`` of the chat message that sends it."""
    return form.message, {
        FORM_KEY: {
            "form_id": form.id,
            "flow_id": flow_id,
            "flow_token": form.key,
            "title": form.title,
            "body": form.message,
            "cta": form.cta,
        }
    }


def interactive_for(spec: dict[str, Any]) -> dict[str, Any] | None:
    """The ``interactive`` object Meta takes: the message, with a button
    that opens the form on its first page."""
    flow_id = str(spec.get("flow_id") or "")
    body = str(spec.get("body") or "")
    cta = str(spec.get("cta") or "")
    if not (flow_id and body and cta):
        return None
    interactive: dict[str, Any] = {
        "type": "flow",
        "body": {"text": body[:MESSAGE_MAX]},
        "action": {
            "name": "flow",
            "parameters": {
                "flow_message_version": "3",
                "flow_id": flow_id,
                "flow_cta": cta[:CTA_MAX],
                "flow_token": str(spec.get("flow_token") or "unused"),
                "flow_action": "navigate",
                "flow_action_payload": {"screen": FIRST_SCREEN},
            },
        },
    }
    title = str(spec.get("title") or "")
    if title:
        interactive["header"] = {"type": "text", "text": title[:60]}
    return interactive


# ---------------------------------------------------------------------------
# Answers
# ---------------------------------------------------------------------------
def _clean_answers(form: WhatsappForm, data: dict[str, Any]) -> dict[str, Any]:
    """What the contact answered, by question: an option question keeps the
    options' texts (Meta sends their positions); empty fields are left out."""
    out: dict[str, Any] = {}
    for question in form.questions or []:
        if not isinstance(question, dict) or not question.get("key"):
            continue
        key = str(question["key"])
        value = data.get(key)
        if question.get("type") in CHOICE_TYPES:
            options = [str(o) for o in question.get("options") or []]
            picked = value if isinstance(value, list) else [value]
            titles: list[str] = []
            for item in picked:
                try:
                    index = int(str(item))
                except (TypeError, ValueError):
                    continue
                if 0 <= index < len(options) and options[index] not in titles:
                    titles.append(options[index])
            if titles:
                out[key] = titles if question.get("type") == "multi" else titles[0]
        elif (text := _text(value, ANSWER_MAX)) is not None:
            out[key] = text
    return out


def _shown(value: Any) -> str:
    return ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)


def response_for(form: WhatsappForm, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """``(content, content_attributes)`` of the chat message that carries a
    finished form: its title, then each answer. Option questions take the
    options' positions. Also used by the web version of the form (F21)."""
    answers = _clean_answers(form, data)
    items = [
        {"label": str(q.get("label") or ""), "value": _shown(answers[q["key"]])}
        for q in form.questions or []
        if isinstance(q, dict) and q.get("key") in answers
    ]
    content = "\n".join([form.title, *(f"{i['label']}: {i['value']}" for i in items)])
    return content, {
        RESPONSE_KEY: {
            "form_id": form.id,
            "title": form.title,
            "answers": answers,
            "items": items,
        }
    }


async def response_from_message(
    session: AsyncSession, *, account_id: int, msg: dict[str, Any]
) -> tuple[str, dict[str, Any]] | None:
    """``(content, content_attributes)`` for a finished form of this account
    (Meta's ``nfm_reply``), or ``None`` for anything else. Never raises: the
    webhook must not fail over a form."""
    try:
        interactive = msg.get("interactive")
        if not isinstance(interactive, dict) or interactive.get("type") != "nfm_reply":
            return None
        reply = interactive.get("nfm_reply")
        raw = reply.get("response_json") if isinstance(reply, dict) else None
        data = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(data, dict):
            return None
        key = data.get(PAYLOAD_KEY)
        if not isinstance(key, str) or not key:
            return None
        form = (await session.exec(select(WhatsappForm).where(WhatsappForm.key == key))).first()
        if form is None or form.account_id != account_id:
            log.info("forms.response.skip reason=unknown_form account_id=%s", account_id)
            return None
        return response_for(form, data)
    except Exception:
        log.exception("forms.response.parse_failed")
        return None


async def record_response(
    session: AsyncSession, *, message: Message, conversation: Conversation
) -> bool:
    """Keep the submission and copy the answers that a question sends to an
    attribute of the contact. A form that isn't this account's (or no longer
    exists) leaves the message as plain text. Never raises."""
    spec = (message.content_attributes or {}).get(RESPONSE_KEY)
    if not isinstance(spec, dict):
        return False
    try:
        async with session.begin_nested():
            form = await session.get(WhatsappForm, int(spec.get("form_id") or 0))
            if form is None or form.account_id != conversation.account_id:
                log.info("forms.response.skip reason=unknown_form message_id=%s", message.id)
                attrs = dict(message.content_attributes or {})
                attrs.pop(RESPONSE_KEY, None)
                message.content_attributes = attrs
                session.add(message)
                await session.flush()
                return False
            raw_answers = spec.get("answers")
            answers: dict[str, Any] = raw_answers if isinstance(raw_answers, dict) else {}
            session.add(
                WhatsappFormResponse(
                    account_id=conversation.account_id,
                    form_id=form.id,
                    contact_id=conversation.contact_id,
                    conversation_id=conversation.id,
                    answers=answers,
                    submitted_at=datetime.now(UTC),
                )
            )
            copies = {
                str(q["contact_attribute"]): _shown(answers[q["key"]])
                for q in form.questions or []
                if isinstance(q, dict) and q.get("contact_attribute") and q.get("key") in answers
            }
            if copies:
                contact = await session.get(Contact, conversation.contact_id)
                if contact is not None:
                    contact.custom_attributes = {**(contact.custom_attributes or {}), **copies}
                    session.add(contact)
            await session.flush()
        return True
    except Exception:
        log.exception("forms.response.record_failed message_id=%s", message.id)
        return False


async def _response_rows(
    session: AsyncSession, form: WhatsappForm
) -> list[tuple[WhatsappFormResponse, str | None, str | None]]:
    rows = (
        await session.exec(
            select(WhatsappFormResponse, Contact.name, Contact.phone_number)
            .join(Contact, col(Contact.id) == col(WhatsappFormResponse.contact_id))
            .where(WhatsappFormResponse.form_id == form.id)
            .order_by(col(WhatsappFormResponse.submitted_at).desc())
        )
    ).all()
    return [(r, name, phone) for r, name, phone in rows]


async def form_report(session: AsyncSession, form: WhatsappForm) -> dict[str, Any]:
    """The form, how many chose each option of its option questions, and
    every submission (newest first)."""
    rows = await _response_rows(session, form)
    summary = []
    for question in form.questions or []:
        if not isinstance(question, dict) or question.get("type") not in CHOICE_TYPES:
            continue
        options = [str(o) for o in question.get("options") or []]
        counts = dict.fromkeys(options, 0)
        for response, _, _ in rows:
            value = (response.answers or {}).get(question["key"])
            for picked in value if isinstance(value, list) else [value]:
                if picked in counts:
                    counts[picked] += 1
        summary.append(
            {
                "key": question["key"],
                "label": question.get("label"),
                "type": question.get("type"),
                "results": [{"option": o, "count": counts[o]} for o in options],
            }
        )
    return {
        **present_form(form, len(rows)),
        "summary": summary,
        "submissions": [
            {
                "id": response.id,
                "contact_id": response.contact_id,
                "contact_name": name,
                "phone_number": phone,
                "conversation_id": response.conversation_id,
                "answers": response.answers or {},
                "submitted_at": response.submitted_at.isoformat(),
            }
            for response, name, phone in rows
        ],
    }


async def responses_table(
    session: AsyncSession, form: WhatsappForm, locale: str
) -> tuple[list[str], list[list[Any]]]:
    """The submissions as spreadsheet rows (headers, rows): who, when, and a
    column per question, headed in the language of whoever downloads them."""
    rows = await _response_rows(session, form)
    questions = [q for q in form.questions or [] if isinstance(q, dict)]
    return (
        [
            t(locale, "forms.export.contact"),
            t(locale, "forms.export.phone"),
            t(locale, "forms.export.date"),
            *(str(q.get("label") or "") for q in questions),
        ],
        [
            [
                name or "",
                phone or "",
                response.submitted_at.isoformat(),
                *(
                    _shown((response.answers or {}).get(q["key"]))
                    if (response.answers or {}).get(q["key"]) is not None
                    else ""
                    for q in questions
                ),
            ]
            for response, name, phone in rows
        ],
    )


__all__ = [
    "FORM_KEY",
    "PAYLOAD_KEY",
    "RESPONSE_KEY",
    "clean_form",
    "create_form",
    "ensure_flow",
    "flow_json",
    "form_message",
    "form_report",
    "get_form",
    "interactive_for",
    "list_forms",
    "present_form",
    "preview_url",
    "record_response",
    "response_counts",
    "response_from_message",
    "responses_table",
    "retire_flows",
    "template_buttons",
]
