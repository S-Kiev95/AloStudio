"""MCP scopes, per-account external assistant settings, tool annotations and
Polar plan guards.

Kept in its own module so existing tool modules stay conflict-free with
concurrent work on ``feat/agente-ia`` (``user_scoped`` inbox filtering).
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.accounts.models import Account
from app.domains.billing.service import plan_allows_inbox_channel, plan_allows_network
from app.domains.inboxes.models import Inbox
from app.domains.publishing.models import Publication, PublicationTarget, PublishingChannel

DEFAULT_NEW_ACCOUNT_EXTERNAL_AGENTS: dict[str, bool] = {
    "allow_operators": False,
    "draft_mode": True,
}

# Tools that write account-wide or public assets: NEVER allowed for ``operate``
# (operators' assistants are limited to conversations, messages, contacts,
# CRM opportunities/activities/companies/billing and appointments).
ADMIN_WRITE_TOOLS: frozenset[str] = frozenset(
    {
        "create_publication",
        "update_publication",
        "retry_publication",
        "cancel_publication",
        "upload_media",
        "refresh_publication_metrics",
        "create_instagram_post",
        "post_instagram_comment",
        "reply_to_instagram_comment",
        "hide_instagram_comment",
        "create_campaign",
        "create_product",
        "update_product",
        "create_label",
    }
)

# Contact-level admin actions that an administrator connected via OAuth
# ``admin_write`` may also invoke (with mandatory confirmation on merge).
OAUTH_ADMIN_CONTACT_TOOLS: frozenset[str] = frozenset(
    {
        "merge_contacts",
        "set_contact_blocked",
    }
)

# System / configuration tools restricted to ``admin`` (or ``admin_write`` for contact merge/block).
ADMIN_ONLY_TOOLS: frozenset[str] = OAUTH_ADMIN_CONTACT_TOOLS | frozenset(
    {
        "list_automation_rules",
        "create_automation_rule",
        "update_automation_rule",
        "delete_automation_rule",
        "list_webhooks",
        "create_webhook",
        "delete_webhook",
        "set_working_hours",
        "list_autoposts",
        "set_autopost_active",
        "list_plugs",
        "set_plug_active",
        "list_help_centers",
        "list_articles",
        "create_article",
        "update_article",
        "delete_company",
    }
)

# Tools whose effects leave AloStudio (send messages, publish posts, launch
# campaigns) or irreversibly alter data (merge contacts, delete rules/hooks).
DESTRUCTIVE_OR_EXTERNAL_TOOLS: frozenset[str] = frozenset(
    {
        "send_message",
        "send_whatsapp_template",
        "send_whatsapp_products",
        "create_conversation",
        "create_publication",
        "update_publication",
        "retry_publication",
        "cancel_publication",
        "create_instagram_post",
        "post_instagram_comment",
        "reply_to_instagram_comment",
        "create_campaign",
        "merge_contacts",
        "delete_automation_rule",
        "delete_webhook",
        "delete_company",
    }
)

# Decision 3: always require explicit human confirmation regardless of draft mode.
ALWAYS_CONFIRM_TOOLS: frozenset[str] = frozenset(
    {
        "create_campaign",
        "send_whatsapp_template",
        "merge_contacts",
    }
)

_READ_PREFIXES = ("list_", "show_", "get_", "search_", "code_graph_")
_EXPLICIT_READ_TOOLS = frozenset(
    {
        "whoami",
        "instagram_products_for_media",
        "preview_payment",
    }
)

# Asked for twice, these do it twice: a second message, a second payment. The
# other writes leave things as they already were.
_ADDING_PREFIXES = ("create_", "send_", "post_", "reply_")
_EXPLICIT_ADDING_TOOLS = frozenset(
    {
        "add_private_note",
        "execute_macro",
        "upload_media",
    }
)

_CHANNEL_TYPE_TO_PLAN_SLUG: dict[str, str] = {
    "Channel::Whatsapp": "whatsapp",
    "Channel::FacebookPage": "facebook",
    "Channel::Instagram": "instagram",
    "Channel::Telegram": "telegram",
    "Channel::Email": "email",
    "Channel::WebWidget": "web_widget",
    "Channel::Api": "api",
    "Channel::TwilioSms": "sms",
    "Channel::Sms": "sms",
}


def external_agents_settings(account: Account | None) -> dict[str, bool]:
    """Read ``account.settings['external_agents']`` with safe defaults."""
    settings = (account.settings or {}) if account is not None else {}
    raw = settings.get("external_agents")
    if not isinstance(raw, dict):
        return {"allow_operators": False, "draft_mode": False}
    return {
        "allow_operators": bool(raw.get("allow_operators", False)),
        "draft_mode": bool(raw.get("draft_mode", False)),
    }


def account_allows_operators(account: Account | None) -> bool:
    return external_agents_settings(account)["allow_operators"]


def account_draft_mode(account: Account | None) -> bool:
    return external_agents_settings(account)["draft_mode"]


def is_read_tool(tool_name: str) -> bool:
    if tool_name in _EXPLICIT_READ_TOOLS:
        return True
    return tool_name.startswith(_READ_PREFIXES)


def is_write_tool(tool_name: str) -> bool:
    return not is_read_tool(tool_name)


def is_adding_tool(tool_name: str) -> bool:
    return tool_name in _EXPLICIT_ADDING_TOOLS or tool_name.startswith(_ADDING_PREFIXES)


def required_scope_for_tool(tool_name: str) -> str:
    """Human/test-facing minimum scope label for ``tool_name``."""
    if tool_name in ADMIN_ONLY_TOOLS:
        return "admin"
    if tool_name in ADMIN_WRITE_TOOLS:
        return "admin_write"
    if is_write_tool(tool_name):
        return "write"
    return "read"


def tool_allowed_for_scope(
    tool_name: str,
    token_scope: str,
    *,
    required_scope: str | None = None,
) -> bool:
    """Enforce granular ``read`` / ``operate`` / ``admin_write`` / ``write`` / ``admin``."""
    if required_scope == "admin" or tool_name in ADMIN_ONLY_TOOLS:
        if token_scope == "admin":
            return True
        if token_scope == "admin_write" and tool_name in OAUTH_ADMIN_CONTACT_TOOLS:
            return True
        return False

    if tool_name in ADMIN_WRITE_TOOLS:
        return token_scope in {"admin_write", "write", "admin"}

    if required_scope in {"write", "operate"} or is_write_tool(tool_name):
        return token_scope in {"operate", "admin_write", "write", "admin"}

    return token_scope in {"read", "operate", "admin_write", "write", "admin"}


def annotations_for_tool(tool_name: str) -> tuple[ToolAnnotations, dict[str, Any] | None]:
    """MCP ``ToolAnnotations`` and optional ``_meta`` for ``tool_name``."""
    if is_read_tool(tool_name):
        ann = ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    elif tool_name in DESTRUCTIVE_OR_EXTERNAL_TOOLS:
        ann = ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=True,
        )
    else:
        ann = ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
    meta = (
        {"anthropic/requiresUserInteraction": True}
        if tool_name in ALWAYS_CONFIRM_TOOLS
        else None
    )
    return ann, meta


def apply_tool_annotations(mcp: FastMCP) -> None:
    """Attach MCP annotations and confirmation metadata to every registered tool."""
    components = getattr(mcp.local_provider, "_components", {})
    for key, comp in components.items():
        if not str(key).startswith("tool:"):
            continue
        name = getattr(comp, "name", None)
        if not name:
            continue
        ann, meta = annotations_for_tool(name)
        comp.annotations = ann
        if meta:
            existing = dict(getattr(comp, "meta", None) or {})
            existing.update(meta)
            comp.meta = existing


async def ensure_plan_allows_inbox(
    session: AsyncSession, *, account_id: int, inbox: Inbox
) -> None:
    slug = _CHANNEL_TYPE_TO_PLAN_SLUG.get(inbox.channel_type, inbox.channel_type.lower())
    if not await plan_allows_inbox_channel(session, account_id, slug):
        raise ValueError(
            "El plan actual de esta cuenta no incluye este canal. "
            "Un administrador puede actualizar el plan en Ajustes → Facturación."
        )


async def ensure_plan_allows_publishing_channels(
    session: AsyncSession, *, account_id: int, channel_ids: list[int]
) -> None:
    if not channel_ids:
        return
    rows = (
        await session.exec(
            select(PublishingChannel).where(
                PublishingChannel.account_id == account_id,
                col(PublishingChannel.id).in_(set(channel_ids)),
            )
        )
    ).all()
    for ch in rows:
        if not await plan_allows_network(session, account_id, ch.network):
            raise ValueError(
                f"El plan actual de esta cuenta no incluye publicaciones en {ch.network}. "
                "Un administrador puede actualizar el plan en Ajustes → Facturación."
            )


async def ensure_plan_allows_publication(
    session: AsyncSession, *, account_id: int, publication: Publication
) -> None:
    if publication.id is None:
        return
    targets = (
        await session.exec(
            select(PublicationTarget.network).where(
                PublicationTarget.publication_id == publication.id
            )
        )
    ).all()
    for network in set(targets):
        if network and not await plan_allows_network(session, account_id, network):
            raise ValueError(
                f"El plan actual de esta cuenta no incluye publicaciones en {network}. "
                "Un administrador puede actualizar el plan en Ajustes → Facturación."
            )


__all__ = [
    "ADMIN_WRITE_TOOLS",
    "ALWAYS_CONFIRM_TOOLS",
    "DEFAULT_NEW_ACCOUNT_EXTERNAL_AGENTS",
    "DESTRUCTIVE_OR_EXTERNAL_TOOLS",
    "OAUTH_ADMIN_CONTACT_TOOLS",
    "account_allows_operators",
    "account_draft_mode",
    "annotations_for_tool",
    "apply_tool_annotations",
    "ensure_plan_allows_inbox",
    "ensure_plan_allows_publication",
    "ensure_plan_allows_publishing_channels",
    "external_agents_settings",
    "is_adding_tool",
    "is_read_tool",
    "is_write_tool",
    "required_scope_for_tool",
    "tool_allowed_for_scope",
]
