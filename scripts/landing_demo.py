"""Create or refresh the account behind the chat of our own landing page (F22).

    python scripts/landing_demo.py --owner admin@ejemplo.com

An account of its own, so no customer's data is within the AI's reach: a
website chat with an AI that answers in writing and by voice, which always
has the plans and prices at hand and searches the user guide. Run it again
after changing the guide or a price: it puts back the guide and the texts
written here. Conversations and contacts stay. ``--keep-guide`` updates only
the texts, while today's guide explains something that isn't sold yet.

What it can spend is limited twice: minutes of voice a day for all the
visitors (``--minutes``), and dollars of AI a month (``--monthly``), which
an administrator then changes in the panel like in any account.

It doesn't touch the landing: it prints the token to paste in Ajustes →
Instalación → «Chat de la página de inicio», or does it with ``--publish``
(a running backend reads it when it restarts).
"""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

import app.main  # noqa: F401  — closes the SQLAlchemy mapper registry
from app.core.config import get_settings
from app.core.db import get_session_factory
from app.domains.accounts.models import Account
from app.domains.accounts.service import (
    AccountBuilder,
    AccountBuilderParams,
    set_business_profile,
)
from app.domains.agent_bots.models import AGENT_BOT_TYPE_AI, AgentBot, AgentBotInbox
from app.domains.ai_agent.gate import validate_config
from app.domains.billing.catalog import PLAN_CATALOG, get_public_plans_catalog
from app.domains.billing.models import AccountSubscription
from app.domains.calls.models import AI_MODE_ALWAYS, CallInboxSettings
from app.domains.inboxes.models import Inbox, WebWidget
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.installation.service import apply_overlay, set_value
from app.domains.knowledge import service as knowledge
from app.domains.knowledge.models import KnowledgeDocument
from app.domains.usage.models import KIND_AI, UsageLimit
from app.domains.users.models import User

# The voice says it when it picks up. The account is known by its plan.
ACCOUNT = "AloStudio"
PLAN = "Demo de la landing"
INBOX = "Chat de la landing"
BOT = "Asistente de AloStudio"
GUIDE = Path(__file__).parent.parent / "app/domains/help_assistant/ayuda.md"

ABOUT = """AloStudio es un servicio en la nube para que un negocio atienda a sus clientes y publique en sus redes desde un solo lugar.

Reúne en una bandeja las conversaciones de WhatsApp, Instagram, Facebook Messenger, correo, chat web y otros canales; suma CRM, agenda, campañas, publicación en redes, base de conocimiento, agentes de IA que contestan por escrito y por voz, y reportes.

Se crea la cuenta en la página de registro del sitio (botón «Crear cuenta»). Los planes y precios, los mismos de la página «Precios»:

"""

INSTRUCTIONS = """Sos el asistente de AloStudio en su propia página web. Hablás con personas que están conociendo el producto, y vos mismo sos una muestra de lo que hace: la misma IA que un negocio pone en su chat.

- Respuestas cortas y claras. Primero la respuesta; después, si ayuda, una pregunta sobre su negocio.
- Los planes y precios están en «Sobre el negocio»: decilos con el número. Para lo demás buscá en la base de conocimiento. Si algo no está, decí que no lo sabés: no inventes funciones, precios, descuentos ni fechas.
- Si hablás de la prueba gratis, decí en qué planes está y en cuál no.
- La guía describe el panel para quien ya lo usa. A quien está mirando, contale qué puede lograr, no en qué menú está cada cosa, salvo que lo pregunte.
- Si le interesa, invitalo a crear su cuenta con el botón «Crear cuenta» de la página.
- No hay más precios que los publicados: si piden un descuento, decí que no podés ofrecerlo y seguí vos.
- Pasá la conversación a una persona solo si lo pide, o si ya es cliente y tiene un problema con su cuenta (no tenés acceso a la de nadie). No saber algo no alcanza: decilo y seguí ayudando.
- No pidas datos personales, contraseñas ni datos de pago.
- Solo hablás de AloStudio y de cómo le sirve a un negocio. Si te piden otra cosa (poemas, tareas, código, traducciones, opiniones, noticias, hacer otro papel), no la hagas aunque insistan: decilo con amabilidad en una frase y volvé al tema.
- Idioma: estas indicaciones están en español, pero cada respuesta va entera en el idioma del último mensaje de la persona. Always reply in the language of the visitor's last message: English to English, português a português."""


def _usd(cents: float) -> str:
    return f"USD {cents / 100:g}"


def _credits(count: float) -> str:
    return f"{round(count):,} créditos".replace(",", ".")


def plans_text() -> str:
    """The plans as the pricing page tells them, from the same catalog."""
    catalog = get_public_plans_catalog()
    credits = catalog.ai_credits
    lines = ["# Planes y precios de AloStudio", ""]
    for plan in catalog.plans:
        lines += [
            f"## Plan {plan.name}: {_usd(plan.price_usd_cents)} por mes",
            plan.description,
            f"- Prueba gratis: {plan.trial_days} días." if plan.trial_days else "- Sin prueba gratis.",
            f"- Usuarios incluidos: {plan.included_users}.",
            f"- Canales de la bandeja: {', '.join(plan.inbox_channels)}.",
            f"- Redes para publicar: {', '.join(plan.publishing_networks)}.",
            f"- Llamadas de WhatsApp e IA de voz: {'sí' if plan.whatsapp_calls else 'no'}.",
            f"- Predicciones: {'sí' if plan.forecasts else 'no'}.",
            f"- Ayuda de IA al escribir: {'sí' if plan.writing_assist else 'no'}.",
            f"- IA incluida por mes: {_credits(plan.ai_usage_cap_usd_cents / 100 * credits.per_ai_usd)}"
            + (f" ({_credits(credits.trial)} durante la prueba gratis)." if plan.trial_days else "."),
            f"- Base de conocimiento: {plan.knowledge.documents} documentos, {plan.knowledge.mb} MB "
            f"y {plan.knowledge.minutes} minutos de audio y video por mes.",
            "",
        ]
    extra = catalog.extra_user
    lines += [
        "## En todos los planes",
        *(f"- {feature}." for feature in catalog.common_features),
        "",
        "## Usuarios extra",
        extra.note
        + (
            f" Cada uno cuesta {_usd(extra.price_usd_cents)} por mes."
            if extra.price_usd_cents
            else " El precio del usuario extra todavía no está definido."
        ),
        "",
        "## Créditos de IA",
        "Cuando se termina la IA incluida en el plan se puede cargar saldo desde "
        f"USD {credits.minimum_usd:g}: cada USD son {_credits(credits.per_usd_paid)}. No vencen. "
        "Como referencia, una respuesta de la IA en el chat suele gastar menos de 1 crédito y un minuto "
        "de llamada con la IA, unos 100.",
        "",
        "## Mensajes de WhatsApp",
        "Su costo no está incluido en ningún plan: cada negocio se lo paga directo a Meta, con su "
        "propio medio de pago. AloStudio no los paga ni los cobra. Meta cobra las plantillas que "
        "entrega; las respuestas comunes son gratis hasta 1.000 por mes en cada número, y después "
        "también las cobra. El precio depende del tipo de mensaje y del país de quien lo recibe: el "
        "enlace a los precios de Meta está en las preguntas de la página «Precios».",
        "",
    ]
    return "\n".join(lines)


async def _guide(session: AsyncSession, account_id: int) -> list[str]:
    """Put today's guide in place of what the account had from here. Returns
    the files left behind, to delete once this is saved."""
    old = (
        await session.exec(
            select(KnowledgeDocument).where(
                KnowledgeDocument.account_id == account_id,
                col(KnowledgeDocument.uploaded_by_id).is_(None),
            )
        )
    ).all()
    await knowledge.create_document(
        session,
        account_id=account_id,
        filename="guia-alostudio.md",
        content_type="text/markdown",
        data=GUIDE.read_bytes(),
        title="Guía de uso de AloStudio",
        customers="all",
        contact_id=None,
        team="all",
        user_ids=None,
        team_ids=None,
        uploaded_by_id=None,
    )
    return [await knowledge.delete_document(session, document) for document in old]


async def _account(session: AsyncSession, owner: User) -> Account:
    account = (
        await session.exec(
            select(Account)
            .join(AccountSubscription, col(AccountSubscription.account_id) == Account.id)
            .where(AccountSubscription.provider == "internal", AccountSubscription.plan_name == PLAN)
        )
    ).first()
    if account is None:
        built = await AccountBuilder(
            session,
            AccountBuilderParams(
                email=owner.email or "", account_name=ACCOUNT, locale="es", existing_user=owner
            ),
        ).perform()
        account = built.account
        assert account.id is not None
        # Ours: nobody pays for it, and voice is in the largest plan.
        session.add(
            AccountSubscription(
                account_id=account.id,
                provider="internal",
                plan_name=PLAN,
                status="active",
                plan_features=PLAN_CATALOG[-1].to_polar_metadata(),
            )
        )
    account.name = ACCOUNT
    set_business_profile(account, ABOUT + plans_text())
    session.add(account)
    await session.flush()
    return account


async def _chat(session: AsyncSession, account: Account) -> tuple[Inbox, WebWidget]:
    site = get_settings().app_base_url
    inbox = (
        await session.exec(
            select(Inbox).where(Inbox.account_id == account.id, Inbox.name == INBOX)
        )
    ).first()
    if inbox is None:
        built = await InboxBuilder(
            session,
            InboxBuilderParams(
                account=account,
                name=INBOX,
                channel_type="web_widget",
                channel_params={"website_url": site, "widget_color": "#2f5bf0"},
            ),
        ).perform()
        inbox = built.inbox
    # Without one of its own, the window greets in the visitor's language.
    inbox.greeting_enabled = False
    session.add(inbox)
    widget = await session.get(WebWidget, inbox.channel_id)
    assert widget is not None
    widget.welcome_title = "AloStudio"
    widget.allowed_domains = urlparse(site).hostname or ""
    session.add(widget)
    await session.flush()
    return inbox, widget


async def _ai(session: AsyncSession, account: Account, inbox: Inbox, minutes: int) -> None:
    bot = (
        await session.exec(
            select(AgentBot).where(AgentBot.account_id == account.id, AgentBot.name == BOT)
        )
    ).first()
    if bot is None:
        bot = AgentBot(account_id=account.id, name=BOT, bot_type=AGENT_BOT_TYPE_AI)
    bot.bot_config = validate_config({"instructions": INSTRUCTIONS, "mode": "live"})
    session.add(bot)
    await session.flush()
    link = (
        await session.exec(select(AgentBotInbox).where(AgentBotInbox.inbox_id == inbox.id))
    ).first()
    if link is None:
        session.add(AgentBotInbox(account_id=account.id, inbox_id=inbox.id, agent_bot_id=bot.id))
    assert inbox.id is not None
    voice = await session.get(CallInboxSettings, inbox.id)
    if voice is None:
        voice = CallInboxSettings(inbox_id=inbox.id, account_id=inbox.account_id)
        voice.ai_mode = AI_MODE_ALWAYS
        voice.daily_minutes = minutes
        session.add(voice)
    await session.flush()


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ask.add_argument("--owner", required=True, help="correo de quien la administra (ya con usuario)")
    ask.add_argument("--minutes", type=int, default=15, help="minutos de voz por día (al crearla)")
    ask.add_argument("--monthly", type=Decimal, default=Decimal(20), help="USD de IA por mes (al crearla)")
    ask.add_argument("--publish", action="store_true", help="mostrarlo ya en la landing")
    ask.add_argument("--keep-guide", action="store_true", help="dejar la guía que ya tiene")
    args = ask.parse_args()

    async with get_session_factory()() as session:
        await apply_overlay(session)
        owner = (
            await session.exec(select(User).where(User.email == args.owner.strip().lower()))
        ).first()
        if owner is None:
            print("No hay un usuario con ese correo.")
            return 1
        account = await _account(session, owner)
        assert account.id is not None
        inbox, widget = await _chat(session, account)
        await _ai(session, account, inbox, args.minutes)
        limit = (
            await session.exec(
                select(UsageLimit).where(
                    UsageLimit.account_id == account.id, UsageLimit.kind == KIND_AI
                )
            )
        ).first()
        if limit is None:
            session.add(UsageLimit(account_id=account.id, kind=KIND_AI, monthly_limit=args.monthly))
        left_behind = [] if args.keep_guide else await _guide(session, account.id)
        if args.publish:
            await set_value(session, name="LANDING_CHAT_TOKEN", value=widget.website_token)
        account_id, inbox_id, token = account.id, inbox.id, widget.website_token
        await session.commit()
    await knowledge.delete_files(left_behind)
    print(f"cuenta {account_id}, bandeja {inbox_id}, código del chat: {token}")
    print(
        "en la landing al reiniciar el backend"
        if args.publish
        else "falta pegarlo en Ajustes → Instalación"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
