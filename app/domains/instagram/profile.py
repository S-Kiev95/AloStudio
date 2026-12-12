"""Ice breakers and the persistent menu of an Instagram inbox (F21, step 5).

* **Ice breakers**: up to 4 questions a person sees before writing to the
  account for the first time. Tapping one sends it, and Meta tells us as a
  ``postback``.
* **Persistent menu**: buttons always at hand in the chat; each opens a
  link or comes back as a ``postback``.

Both live on Meta (``/me/messenger_profile``), not in our database: what the
screen shows is read back from Meta, so it can't drift from what people see.
Our payloads carry a prefix, so a tap on them counts as a customer's (see
:func:`is_ours`), like a tap on a button inside one of our messages.
"""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.inboxes.models import Inbox, InstagramChannel
from app.domains.instagram import connect_service, graph

ICE_BREAKER_PREFIX = "ib:"
MENU_PREFIX = "menu:"
MAX_ICE_BREAKERS = 4
QUESTION_MAX = 80
MAX_MENU_ITEMS = 20
MENU_TITLE_MAX = 30
_TIMEOUT = httpx.Timeout(20.0, connect=10.0)


def is_ours(payload: str, instagram_id: str) -> bool:
    """A tap on this account's ice breakers or menu: the customer's.

    The payload names the account, because two of our accounts can talk to
    each other: when one taps the other's menu, Meta tells both, and only
    the account that owns the menu should take it as a customer's tap.
    """
    return payload.startswith(
        (f"{ICE_BREAKER_PREFIX}{instagram_id}:", f"{MENU_PREFIX}{instagram_id}:")
    )


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


def _is_link(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


class MenuItem(BaseModel):
    title: str = ""
    url: str = ""


class ProfileIn(BaseModel):
    ice_breakers: list[str] = Field(default_factory=list)
    menu: list[MenuItem] = Field(default_factory=list)


def normalize(body: ProfileIn) -> tuple[list[str], list[dict[str, str]]]:
    """What will go to Meta, or 422 with what to fix."""
    questions: list[str] = []
    for raw in body.ice_breakers:
        q = raw.strip()
        if not q or q.lower() in (x.lower() for x in questions):
            continue
        if len(q) > QUESTION_MAX:
            raise _unprocessable(f"La pregunta «{q[:20]}…» pasa de {QUESTION_MAX} caracteres.")
        questions.append(q)
    if len(questions) > MAX_ICE_BREAKERS:
        raise _unprocessable(f"Instagram acepta hasta {MAX_ICE_BREAKERS} preguntas.")
    menu: list[dict[str, str]] = []
    for item in body.menu:
        title, url = item.title.strip(), item.url.strip()
        if not title:
            if url:
                raise _unprocessable("Cada opción del menú necesita un nombre.")
            continue
        if title.lower() in (m["title"].lower() for m in menu):
            continue
        if len(title) > MENU_TITLE_MAX:
            raise _unprocessable(f"«{title[:20]}…» pasa de {MENU_TITLE_MAX} caracteres.")
        if url and not _is_link(url):
            raise _unprocessable(f"El link de «{title}» tiene que empezar con https://.")
        menu.append({"title": title, "url": url} if url else {"title": title})
    if len(menu) > MAX_MENU_ITEMS:
        raise _unprocessable(f"El menú acepta hasta {MAX_MENU_ITEMS} opciones.")
    return questions, menu


def for_meta(questions: list[str], menu: list[dict[str, str]], instagram_id: str) -> dict[str, Any]:
    """The ``messenger_profile`` body for both properties."""
    return {
        "platform": "instagram",
        "ice_breakers": [
            {
                "locale": "default",
                "call_to_actions": [
                    {"question": q, "payload": f"{ICE_BREAKER_PREFIX}{instagram_id}:{q}"}
                    for q in questions
                ],
            }
        ],
        "persistent_menu": [
            {
                "locale": "default",
                "call_to_actions": [
                    {"type": "web_url", "title": m["title"], "url": m["url"]}
                    if m.get("url")
                    else {
                        "type": "postback",
                        "title": m["title"],
                        "payload": f"{MENU_PREFIX}{instagram_id}:{m['title']}",
                    }
                    for m in menu
                ],
            }
        ],
    }


def from_meta(data: Any) -> dict[str, Any]:
    """Meta's ``GET messenger_profile`` answer, as the screen shows it."""
    rows = data.get("data") if isinstance(data, dict) else None
    questions: list[str] = []
    menu: list[dict[str, str]] = []
    for row in rows if isinstance(rows, list) else []:
        for block in row.get("ice_breakers") or []:
            if block.get("locale", "default") == "default":
                questions = [
                    str(c.get("question") or "") for c in block.get("call_to_actions") or []
                ]
        for block in row.get("persistent_menu") or []:
            if block.get("locale", "default") == "default":
                menu = [
                    {"title": str(c.get("title") or ""), "url": str(c.get("url") or "")}
                    for c in block.get("call_to_actions") or []
                ]
    # Ice breakers set through Instagram Login come back as the bare list.
    if not questions and isinstance(rows, list):
        for row in rows:
            if (
                isinstance(row, dict)
                and "call_to_actions" in row
                and row.get("locale", "default") == "default"
            ):
                questions = [str(c.get("question") or "") for c in row.get("call_to_actions") or []]
    return {"ice_breakers": [q for q in questions if q], "menu": [m for m in menu if m["title"]]}


router = APIRouter(
    prefix="/api/v1/accounts/{account_id}/inboxes/{inbox_id}/instagram_profile",
    tags=["instagram"],
)


async def _channel(
    session: AsyncSession, *, account_id: int, inbox_id: int
) -> tuple[InstagramChannel, str]:
    inbox = (
        await session.exec(
            select(Inbox).where(
                Inbox.id == inbox_id,
                Inbox.account_id == account_id,
                Inbox.channel_type == "Channel::Instagram",
            )
        )
    ).first()
    channel = await session.get(InstagramChannel, inbox.channel_id) if inbox else None
    if channel is None or not channel.access_token:
        raise ChatwootHTTPException(
            status_code=404, detail={"error": "Resource could not be found"}
        )
    setting = await connect_service.get_channel_setting(
        session, channel_instagram_id=channel.id or 0
    )
    return channel, graph.host_for_login_type(setting.login_type if setting else None)


def _meta_failed(resp: httpx.Response) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=502,
        detail={"message": f"Instagram no lo aceptó: {graph.meta_error_text(resp)}"},
    )


async def _read(channel: InstagramChannel, host: str) -> dict[str, Any]:
    with graph.graph_host(host):
        url = f"{graph.graph_base()}/me/messenger_profile"
    params = {"fields": "ice_breakers,persistent_menu", "access_token": channel.access_token}
    if host != "graph.instagram.com":
        params["platform"] = "instagram"
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(url, params=params)
    except httpx.HTTPError as exc:
        raise ChatwootHTTPException(
            status_code=502, detail={"message": "No se pudo hablar con Instagram."}
        ) from exc
    if resp.status_code >= 400:
        raise _meta_failed(resp)
    return from_meta(resp.json())


@router.get("")
async def show_profile(
    inbox_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """The ice breakers and the menu as Instagram has them now."""
    assert ctx.account.id is not None
    channel, host = await _channel(session, account_id=ctx.account.id, inbox_id=inbox_id)
    return await _read(channel, host)


@router.put("")
async def update_profile(
    inbox_id: Annotated[int, Path()],
    body: ProfileIn,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Replace both on Instagram; an empty list takes that one away."""
    assert ctx.account.id is not None
    channel, host = await _channel(session, account_id=ctx.account.id, inbox_id=inbox_id)
    questions, menu = normalize(body)
    with graph.graph_host(host):
        url = f"{graph.graph_base()}/me/messenger_profile"
    params = {"access_token": channel.access_token}
    if host != "graph.instagram.com":
        params["platform"] = "instagram"
    full = for_meta(questions, menu, str(channel.instagram_id))
    to_set: dict[str, Any] = {"platform": "instagram"}
    to_delete: list[str] = []
    for key, has in (("ice_breakers", questions), ("persistent_menu", menu)):
        if has:
            to_set[key] = full[key]
        else:
            # Meta refuses an empty list; taking it away is a DELETE.
            to_delete.append(key)
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            if len(to_set) > 1:
                resp = await client.post(url, params=params, json=to_set)
                if resp.status_code >= 400:
                    raise _meta_failed(resp)
            if to_delete:
                resp = await client.request(
                    "DELETE", url, params=params, json={"fields": to_delete}
                )
                if resp.status_code >= 400:
                    raise _meta_failed(resp)
    except httpx.HTTPError as exc:
        raise ChatwootHTTPException(
            status_code=502, detail={"message": "No se pudo hablar con Instagram."}
        ) from exc
    return {
        "ice_breakers": questions,
        "menu": [{"title": m["title"], "url": m.get("url", "")} for m in menu],
    }


__all__ = [
    "ICE_BREAKER_PREFIX",
    "MAX_ICE_BREAKERS",
    "MAX_MENU_ITEMS",
    "MENU_PREFIX",
    "MENU_TITLE_MAX",
    "QUESTION_MAX",
    "for_meta",
    "from_meta",
    "is_ours",
    "normalize",
    "router",
]
