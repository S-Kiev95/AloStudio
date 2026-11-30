"""MCP help guide: ``search_alostudio_help`` tool and ``alostudio://help/manual`` resource.

Reuses the verified UI manual (``app/domains/help_assistant/ayuda.md``) and
screen map (``app/domains/help_assistant/screens.py``) so external AI
assistants never invent menu names, buttons or panel URLs.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from fastmcp import FastMCP
from sqlmodel import select

from app.domains.help_assistant import knowledge
from app.domains.help_assistant.screens import SCREENS, Screen
from app.domains.oauth.service import issuer
from app.domains.users.models import ACCOUNT_USER_ROLE_ADMINISTRATOR, AccountUser
from app.mcp.context import MCPContext, current_mcp_context
from app.mcp.permissions import requires

_STOPWORDS = frozenset(
    {
        "de",
        "la",
        "el",
        "los",
        "las",
        "un",
        "una",
        "en",
        "por",
        "para",
        "con",
        "del",
        "al",
        "como",
        "donde",
        "que",
        "se",
        "mi",
        "mis",
        "tu",
        "tus",
        "su",
        "sus",
        "es",
        "son",
        "hay",
        "puedo",
        "hago",
        "hacer",
        "ver",
        "ir",
        "alostudio",
    }
)


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9_]{2,}", _fold(text))
    return [w for w in words if w not in _STOPWORDS]


async def _user_is_admin(ctx: MCPContext) -> bool:
    if ctx.user.id is None:
        return ctx.scope in {"admin", "admin_write", "write"}
    membership = (
        await ctx.session.exec(
            select(AccountUser).where(
                AccountUser.account_id == ctx.account.id,
                AccountUser.user_id == ctx.user.id,
            )
        )
    ).first()
    if membership is None:
        return False
    return membership.role == ACCOUNT_USER_ROLE_ADMINISTRATOR


def _screen_url(account_id: int, screen: Screen) -> str:
    base = f"{issuer()}/accounts/{account_id}"
    return f"{base}/{screen.path}" if screen.path else base


def _present_screen(key: str, screen: Screen, *, account_id: int, is_admin: bool) -> dict[str, Any]:
    can_open = is_admin or not screen.admin
    item: dict[str, Any] = {
        "key": key,
        "menu": screen.label,
        "admin_only": screen.admin,
        "can_open": can_open,
    }
    if can_open:
        item["url"] = _screen_url(account_id, screen)
    return item


def rank_help_sections(question: str, *, limit: int = 5) -> list[knowledge.Section]:
    """Score sections from ``ayuda.md`` against ``question``."""
    all_sections = list(knowledge.sections())
    q_tokens = _tokens(question)
    if not q_tokens:
        return all_sections[:limit]

    scored: list[tuple[int, int, knowledge.Section]] = []
    for idx, sec in enumerate(all_sections):
        title_f = _fold(sec.title)
        text_f = _fold(sec.text)
        screens_f = " ".join(
            f"{k} {_fold(SCREENS[k].label)}" for k in sec.screens if k in SCREENS
        )
        score = 0
        for tok in q_tokens:
            stem = tok[:-1] if len(tok) > 4 and tok.endswith("s") else tok
            if stem in title_f:
                score += 4
            if stem in screens_f:
                score += 3
            if stem in text_f:
                score += 2
        if score > 0:
            scored.append((score, -idx, sec))

    scored.sort(reverse=True)
    return [sec for _, _, sec in scored[:limit]]


def render_manual(*, account_id: int, is_admin: bool) -> str:
    lines = [
        f"# Manual de interfaz de AloStudio (cuenta #{account_id})",
        "",
        "Usá exactamente estos nombres de menús y enlaces directos al guiar al usuario.",
        "",
        "## Pantallas disponibles",
    ]
    for key, screen in SCREENS.items():
        if screen.admin and not is_admin:
            lines.append(f"- **{screen.label}** (`{key}`): solo administradores")
        else:
            lines.append(f"- **{screen.label}** (`{key}`): {_screen_url(account_id, screen)}")
    lines.append("")
    for sec in knowledge.sections():
        menu_labels = ", ".join(SCREENS[k].label for k in sec.screens if k in SCREENS)
        lines.append(f"## {sec.title}")
        lines.append(f"Menú: {menu_labels}")
        lines.append(sec.text)
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="search_alostudio_help")
    @requires("read")
    async def search_alostudio_help(question: str) -> dict[str, Any]:
        """Search AloStudio's official UI guide and real panel routes.

        Call this whenever the user asks *where* something is in the AloStudio
        web panel, *how* to configure a feature, or needs a direct link to a
        screen. Never guess menu paths or URLs — use the ``menu`` names and
        ``url`` links returned here.
        """
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        is_admin = await _user_is_admin(ctx)
        matched = rank_help_sections(question, limit=5)

        results: list[dict[str, Any]] = []
        seen_screens: set[str] = set()
        for sec in matched:
            sec_screens = []
            for key in sec.screens:
                if key in SCREENS:
                    seen_screens.add(key)
                    sec_screens.append(
                        _present_screen(key, SCREENS[key], account_id=ctx.account.id, is_admin=is_admin)
                    )
            results.append(
                {
                    "title": sec.title,
                    "guide": sec.text,
                    "screens": sec_screens,
                }
            )

        # Also match screen labels directly even if no section matched strongly.
        q_tokens = _tokens(question)
        extra_screens: list[dict[str, Any]] = []
        for key, screen in SCREENS.items():
            if key in seen_screens:
                continue
            haystack = f"{key} {_fold(screen.label)}"
            if any((t[:-1] if len(t) > 4 and t.endswith("s") else t) in haystack for t in q_tokens):
                extra_screens.append(
                    _present_screen(key, screen, account_id=ctx.account.id, is_admin=is_admin)
                )

        return {
            "account_id": ctx.account.id,
            "user_role": "administrator" if is_admin else "operator",
            "known": bool(results or extra_screens),
            "sections": results,
            "matching_screens": extra_screens,
        }

    @mcp.resource(
        "alostudio://help/manual",
        name="Manual de ayuda y pantallas de AloStudio",
        description=(
            "Guía completa verificada de menús, botones y URLs reales del panel "
            "web de AloStudio para la cuenta conectada."
        ),
        mime_type="text/markdown",
    )
    async def help_manual_resource() -> str:
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        is_admin = await _user_is_admin(ctx)
        return render_manual(account_id=ctx.account.id, is_admin=is_admin)


__all__ = ["rank_help_sections", "register", "render_manual"]
