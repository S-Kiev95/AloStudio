"""MCP tools — message operations.

The headline tool here is ``send_message`` — how an AI agent actually
replies. Goes through ``MessageBuilder`` so:
  * The post-create event cascade fires (reporting, AgentBot relay,
    webhooks).
  * Flooding cap is enforced.
  * Outbound channel routing kicks in (email, WhatsApp, Telegram,
    etc. — the message gets sent to the contact via the right
    transport).

``user_id`` for outgoing messages: when the MCP token has a bound
user, we sender_type=User + sender_id=that user. Otherwise the
message is sent without a sender (Chatwoot accepts this — shows as
"system" on the wire).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastmcp import FastMCP
from sqlalchemy.orm.attributes import flag_modified
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.conversations.events import CONVERSATION_UPDATED, dispatcher
from app.domains.conversations.message_search import search_messages
from app.domains.conversations.models import (
    Conversation,
    Message,
    message_status_to_str,
    message_type_to_str,
)
from app.domains.conversations.presenters import present_attachment_outside
from app.domains.conversations.service import (
    MessageBuilderParams,
    _AttachmentSpec,
    create_message,
)
from app.domains.inboxes.models import (
    CHANNEL_TYPE_WHATSAPP,
    Inbox,
    WhatsappChannel,
)
from app.domains.media_library import service as media_svc
from app.domains.whatsapp.template_processor import (
    FILE_HEADERS,
    find_approved_template,
    flow_buttons,
    header_format,
    quick_replies,
)
from app.mcp.context import MCPContext, current_mcp_context
from app.mcp.permissions import ensure_conversation_visible, ensure_inbox_visible, requires
from app.mcp.scopes import account_draft_mode, ensure_plan_allows_inbox


async def _find_conv(conversation_id: int) -> Conversation:
    ctx = current_mcp_context()
    conv = await ctx.session.get(Conversation, conversation_id)
    if conv is None or conv.account_id != ctx.account.id:
        raise ValueError(
            f"conversation {conversation_id} not found in this account"
        )
    await ensure_conversation_visible(conv)
    return conv


async def _find_message(message_id: int) -> Message:
    ctx = current_mcp_context()
    msg = await ctx.session.get(Message, message_id)
    if msg is None or msg.account_id != ctx.account.id:
        raise ValueError(
            f"message {message_id} not found in this account"
        )
    if ctx.user_scoped:
        conv = await ctx.session.get(Conversation, msg.conversation_id)
        try:
            await ensure_conversation_visible(conv)  # type: ignore[arg-type]
        except ValueError:
            raise ValueError(f"message {message_id} not found in this account") from None
    return msg


def _present(msg: Message) -> dict[str, Any]:
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "content": msg.content,
        "attachments": [present_attachment_outside(a) for a in msg.attachments],
        "message_type": message_type_to_str(msg.message_type),
        "private": bool(msg.private),
        "status": message_status_to_str(msg.status),
        "sender_type": msg.sender_type,
        "sender_id": msg.sender_id,
        "content_attributes": msg.content_attributes or {},
        "additional_attributes": msg.additional_attributes or {},
        "source_id": msg.source_id,
        "created_at": (
            int(msg.created_at.timestamp()) if msg.created_at else None
        ),
    }


_FILE_TYPES = frozenset({"image", "audio", "video", "file"})


def mcp_via_attributes(ctx: MCPContext) -> dict[str, Any]:
    """Metadata attached to messages created by external MCP assistants.
    The panel's Agent sends as the person, who confirmed the exact text."""
    if ctx.auth_kind == "panel":
        return {}
    attrs: dict[str, Any] = {
        "via": "mcp",
        "app_name": ctx.app_name or "MCP",
    }
    if ctx.user.id is not None:
        attrs["sender_name"] = ctx.user.display_name or ctx.user.name
    return attrs


def replies_as_drafts(ctx: MCPContext) -> bool:
    """The account's draft mode is for external assistants; the panel's
    Agent already had the person confirm the reply."""
    return ctx.auth_kind != "panel" and account_draft_mode(ctx.account)


async def save_conversation_draft(
    session: AsyncSession,
    *,
    conv: Conversation,
    ctx: MCPContext,
    content: str,
    attachments_meta: list[dict[str, Any]],
) -> dict[str, Any]:
    """Store a pending MCP reply draft on the conversation for human review."""
    draft: dict[str, Any] = {
        "content": content,
        "attachments": attachments_meta,
        "app_name": ctx.app_name or "MCP",
        "author_name": (
            (ctx.user.display_name or ctx.user.name) if ctx.user.id is not None else None
        ),
        "created_at": int(datetime.now(UTC).timestamp()),
    }
    additional = dict(conv.additional_attributes or {})
    additional["mcp_draft"] = draft
    conv.additional_attributes = additional
    flag_modified(conv, "additional_attributes")
    session.add(conv)
    await session.flush()
    await session.refresh(conv)
    await dispatcher.dispatch(
        session,
        CONVERSATION_UPDATED,
        conversation=conv,
        changed_attributes={"additional_attributes": [None, additional]},
    )
    return draft


async def _attachment_specs(
    raw: list[dict[str, Any]] | None,
) -> tuple[list[_AttachmentSpec] | None, list[dict[str, Any]]]:
    """Resolve ``[{"media_id": 12}]`` (from list_media) or
    ``[{"url": "https://…", "file_type": "image"}]`` into attachment specs."""
    if not raw:
        return None, []
    ctx = current_mcp_context()
    assert ctx.account.id is not None
    media_ids = [
        int(item["media_id"])
        for item in raw
        if isinstance(item, dict) and item.get("media_id") is not None
    ]
    assets_by_id = (
        await media_svc.get_assets(
            ctx.session, account_id=ctx.account.id, asset_ids=media_ids
        )
        if media_ids
        else {}
    )
    specs: list[_AttachmentSpec] = []
    meta_out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("each attachment must be an object")
        if item.get("media_id") is not None:
            mid = int(item["media_id"])
            asset = assets_by_id.get(mid)
            if asset is None:
                raise ValueError(f"media {mid} not found in this account")
            url = media_svc.asset_public_url(asset)
            specs.append(
                _AttachmentSpec(
                    file_type=asset.kind,
                    external_url=url,
                    fallback_title=asset.filename,
                )
            )
            meta_out.append(
                {"media_id": mid, "url": url, "file_type": asset.kind, "filename": asset.filename}
            )
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith("https://"):
            raise ValueError("each attachment needs a media_id or a public https url")
        file_type = str(item.get("file_type") or "file")
        if file_type not in _FILE_TYPES:
            raise ValueError(f"file_type must be one of {sorted(_FILE_TYPES)}")
        specs.append(_AttachmentSpec(file_type=file_type, external_url=url))
        meta_out.append({"url": url, "file_type": file_type})
    return specs, meta_out


async def _whatsapp_channel(inbox_id: int) -> WhatsappChannel:
    ctx = current_mcp_context()
    inbox = await ctx.session.get(Inbox, inbox_id)
    if inbox is None or inbox.account_id != ctx.account.id:
        raise ValueError(f"inbox {inbox_id} not found in this account")
    if inbox.channel_type != CHANNEL_TYPE_WHATSAPP:
        raise ValueError(f"inbox {inbox_id} is not a WhatsApp inbox")
    channel = await ctx.session.get(WhatsappChannel, inbox.channel_id)
    if channel is None:
        raise ValueError(f"inbox {inbox_id} has no WhatsApp channel")
    return channel


def _body_text(template: dict[str, Any]) -> str:
    for component in template.get("components") or []:
        if isinstance(component, dict) and str(component.get("type")).upper() == "BODY":
            return str(component.get("text") or "")
    return ""


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="list_messages")
    @requires("read")
    async def list_messages(
        conversation_id: int,
        before_id: int | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Paginate messages on a conversation, newest-first.

        Pass ``before_id`` to walk backward — for fetching a chunk
        older than the previous batch. Limit capped at 200.

        ``attachments`` are the files that came with it: the link in
        ``data_url`` opens without signing in, for one hour, and an audio
        says its words in ``transcribed_text`` (empty until it is
        transcribed).
        """
        conv = await _find_conv(conversation_id)
        ctx = current_mcp_context()
        limit = min(max(1, limit), 200)
        stmt = select(Message).where(Message.conversation_id == conv.id)
        if before_id is not None:
            stmt = stmt.where(Message.id < before_id)
        stmt = stmt.order_by(Message.id.desc()).limit(limit)
        rows = list((await ctx.session.exec(stmt)).all())
        return {
            "conversation_id": conv.id,
            "messages": [_present(m) for m in rows],
        }

    @mcp.tool(name="search_messages")
    @requires("read")
    async def search_messages_tool(
        query: str,
        conversation_id: int | None = None,
        page: int = 1,
    ) -> dict[str, Any]:
        """Find messages by what they say, across every conversation or
        inside one.

        Accents and capitals are ignored, a word finds its other forms
        ("cuota" finds "cuotas"), a fragment is enough, and a typo of two
        swapped letters still matches. Accepts quotes for an exact phrase
        and ``-palabra`` to exclude one. Also finds what voice notes say and
        the text in images (a screenshot, a receipt): those hits come with
        ``in_audio`` or ``in_image``. Returns the matching messages with
        a snippet, the conversation, contact and date — 20 per page; ask
        for the next ``page`` while ``has_more`` is true. Then use
        ``list_messages`` on the conversation for the full context.
        ``conversation_id`` is the internal id, as everywhere in these
        tools.
        """
        ctx = current_mcp_context()
        display_id = None
        if conversation_id is not None:
            display_id = (await _find_conv(conversation_id)).display_id
        result = await search_messages(
            ctx.session,
            account_id=ctx.account.id,
            # Acting as a panel user: only their inboxes, as in the Bandeja.
            current_user_id=ctx.user.id if ctx.user_scoped else None,
            q=query,
            conversation_display_id=display_id,
            page=max(page, 1),
        )
        # The search speaks the panel's conversation number; these tools
        # take the internal id (``conversation_display_id`` keeps the number).
        numbers = {m["conversation_id"] for m in result["payload"]}
        ids = dict(
            (
                await ctx.session.exec(
                    select(Conversation.display_id, Conversation.id).where(
                        Conversation.account_id == ctx.account.id,
                        Conversation.display_id.in_(numbers),  # type: ignore[union-attr]
                    )
                )
            ).all()
        ) if numbers else {}
        messages = [
            {**m, "conversation_id": ids.get(m["conversation_id"]), "conversation_display_id": m["conversation_id"]}
            for m in result["payload"]
        ]
        return {"messages": messages, **result["meta"]}

    @mcp.tool(name="show_message")
    @requires("read")
    async def show_message(message_id: int) -> dict[str, Any]:
        """Read one message with full content_attributes."""
        msg = await _find_message(message_id)
        return _present(msg)

    @mcp.tool(name="send_message")
    @requires("write")
    async def send_message(
        conversation_id: int,
        content: str | None = None,
        private: bool = False,
        attachments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Reply to the conversation as the agent.

        With ``private=true`` becomes a private note (not visible to
        the contact — used for handoff comments). With
        ``private=false`` (default) the message is delivered to the
        contact via the conversation's channel (email, WhatsApp,
        Telegram, etc.) by the outbound listener cascade.

        ``attachments``: ``[{"media_id": id}]`` from ``list_media`` or
        ``[{"url": "https://…", "file_type": "image"}]`` (``image``, ``audio``,
        ``video`` or ``file``), public URLs; the text goes as the caption.
        The ``data_url`` of a received file expires: to send that image or
        video on, copy it first with ``upload_media``.
        When the account has draft mode enabled, outgoing customer replies are
        saved as a draft in the inbox for one-click human approval. On WhatsApp,
        outside the 24 h window use send_whatsapp_template instead."""
        specs, att_meta = await _attachment_specs(attachments)
        if not (isinstance(content, str) and content.strip()) and not specs:
            raise ValueError("content can't be blank")
        conv = await _find_conv(conversation_id)
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        if not private:
            inbox = await ctx.session.get(Inbox, conv.inbox_id)
            if inbox is not None:
                await ensure_plan_allows_inbox(
                    ctx.session, account_id=ctx.account.id, inbox=inbox
                )
            if replies_as_drafts(ctx):
                draft = await save_conversation_draft(
                    ctx.session,
                    conv=conv,
                    ctx=ctx,
                    content=(content or "").strip(),
                    attachments_meta=att_meta,
                )
                return {
                    "status": "draft",
                    "draft": True,
                    "conversation_id": conv.id,
                    "mcp_draft": draft,
                }
        msg = await create_message(
            ctx.session,
            conversation=conv,
            params=MessageBuilderParams(
                content=content or "",
                message_type="outgoing",
                private=private,
                attachments=specs,
                additional_attributes=mcp_via_attributes(ctx),
            ),
            user_id=ctx.user.id,
        )
        return _present(msg)

    @mcp.tool(name="draft_message")
    @requires("write")
    async def draft_message(
        conversation_id: int,
        content: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Leave a reply draft in the conversation so a human operator in the
        AloStudio inbox can review, edit or send it with one click."""
        specs, att_meta = await _attachment_specs(attachments)
        if not (isinstance(content, str) and content.strip()) and not specs:
            raise ValueError("content can't be blank")
        conv = await _find_conv(conversation_id)
        ctx = current_mcp_context()
        draft = await save_conversation_draft(
            ctx.session,
            conv=conv,
            ctx=ctx,
            content=(content or "").strip(),
            attachments_meta=att_meta,
        )
        return {
            "status": "draft",
            "draft": True,
            "conversation_id": conv.id,
            "mcp_draft": draft,
        }

    @mcp.tool(name="list_whatsapp_templates")
    @requires("read")
    async def list_whatsapp_templates(inbox_id: int) -> dict[str, Any]:
        """Approved WhatsApp templates of a WhatsApp inbox: name, language,
        category, body text, how many ``{{n}}`` variables it takes and its
        ``header`` (TEXT, IMAGE, VIDEO, DOCUMENT or null). Only approved ones
        without a file header can be sent here (send_whatsapp_template).
        ``quick_replies`` are its quick-reply buttons: a campaign can send it
        as a poll whose options are those, in order (create_campaign).
        ``opens_form`` says it has a button that opens a WhatsApp form."""
        await ensure_inbox_visible(inbox_id)
        channel = await _whatsapp_channel(inbox_id)
        templates = []
        for tpl in channel.message_templates or []:
            if not isinstance(tpl, dict) or str(tpl.get("status", "")).upper() != "APPROVED":
                continue
            body = _body_text(tpl)
            templates.append(
                {
                    "name": tpl.get("name"),
                    "language": tpl.get("language"),
                    "category": tpl.get("category"),
                    "body": body,
                    "variables": body.count("{{"),
                    "header": header_format(tpl),
                    "quick_replies": [text for _, text in quick_replies(tpl)],
                    "opens_form": bool(flow_buttons(tpl)),
                }
            )
        return {"inbox_id": inbox_id, "templates": templates}

    @mcp.tool(name="send_whatsapp_template")
    @requires("write")
    async def send_whatsapp_template(
        conversation_id: int,
        name: str,
        language: str,
        body_params: list[str] | None = None,
    ) -> dict[str, Any]:
        """Send an approved WhatsApp template (list_whatsapp_templates) on a
        WhatsApp conversation. It is the only way to write to a contact who
        has not written in the last 24 h. ``body_params`` fill ``{{1}}``,
        ``{{2}}``… in order. Meta charges each template it delivers."""
        conv = await _find_conv(conversation_id)
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        inbox = await ctx.session.get(Inbox, conv.inbox_id)
        if inbox is not None:
            await ensure_plan_allows_inbox(ctx.session, account_id=ctx.account.id, inbox=inbox)
        channel = await _whatsapp_channel(conv.inbox_id)
        template = find_approved_template(channel.message_templates, name, language)
        if template is None:
            raise ValueError(
                f"no approved template {name!r} in {language!r}; see list_whatsapp_templates"
            )
        if header_format(template) in FILE_HEADERS:
            raise ValueError(
                f"template {name!r} has a {header_format(template)} header: "
                "send it from the AloStudio inbox, where the file is picked"
            )
        params = [str(p) for p in body_params or []]
        body = _body_text(template)
        if body.count("{{") != len(params):
            raise ValueError(
                f"template {name!r} takes {body.count('{{')} body params, got {len(params)}"
            )
        text = body
        for position, value in enumerate(params, start=1):
            text = text.replace(f"{{{{{position}}}}}", value)
        ctx = current_mcp_context()
        msg = await create_message(
            ctx.session,
            conversation=conv,
            params=MessageBuilderParams(
                content=text or name,
                message_type="outgoing",
                template_params={
                    "name": name,
                    "language": language,
                    "processed_params": {
                        "body": {str(i): v for i, v in enumerate(params, start=1)}
                    },
                },
                additional_attributes=mcp_via_attributes(ctx),
            ),
            user_id=ctx.user.id,
        )
        return _present(msg)

    @mcp.tool(name="list_catalog_products")
    @requires("read")
    async def list_catalog_products() -> dict[str, Any]:
        """Products of the account's Meta catalogue that can be sent on
        WhatsApp (send_whatsapp_products): id, name, price, image and link."""
        from app.domains.whatsapp.catalog import (
            catalog_id_for,
            present_product,
            sendable_products,
        )

        ctx = current_mcp_context()
        assert ctx.account.id is not None
        return {
            "catalog_id": await catalog_id_for(ctx.session, ctx.account.id),
            "products": [
                present_product(p) for p in await sendable_products(ctx.session, ctx.account.id)
            ],
        }

    @mcp.tool(name="send_whatsapp_products")
    @requires("write")
    async def send_whatsapp_products(
        conversation_id: int,
        product_ids: list[int],
        body: str | None = None,
        header: str | None = None,
    ) -> dict[str, Any]:
        """Send catalogue products (list_catalog_products) on a WhatsApp
        conversation: one shows as a product card, several (up to 30) as a
        list the contact can add to a cart and order. ``header`` titles a
        list. Only within 24 h of the contact's last message."""
        from app.domains.conversations.router import _whatsapp_window_open
        from app.domains.whatsapp.catalog import build_products_message

        conv = await _find_conv(conversation_id)
        await _whatsapp_channel(conv.inbox_id)
        ctx = current_mcp_context()
        assert ctx.account.id is not None
        inbox = await ctx.session.get(Inbox, conv.inbox_id)
        if inbox is not None:
            await ensure_plan_allows_inbox(ctx.session, account_id=ctx.account.id, inbox=inbox)
        if not await _whatsapp_window_open(ctx.session, conv):
            raise ValueError(
                "more than 24 h since the contact's last message; send a template instead"
            )
        content, attrs = await build_products_message(
            ctx.session,
            account_id=ctx.account.id,
            product_ids=product_ids,
            body=body,
            header=header,
        )
        msg = await create_message(
            ctx.session,
            conversation=conv,
            params=MessageBuilderParams(
                content=content,
                message_type="outgoing",
                content_attributes=attrs,
                additional_attributes=mcp_via_attributes(ctx),
            ),
            user_id=ctx.user.id,
        )
        return _present(msg)

    @mcp.tool(name="add_private_note")
    @requires("write")
    async def add_private_note(
        conversation_id: int,
        content: str,
    ) -> dict[str, Any]:
        """Sugar for ``send_message(..., private=true)`` — pins the
        common "agent leaves a note for the human takeover" pattern."""
        if not isinstance(content, str) or not content.strip():
            raise ValueError("content can't be blank")
        conv = await _find_conv(conversation_id)
        ctx = current_mcp_context()
        msg = await create_message(
            ctx.session,
            conversation=conv,
            params=MessageBuilderParams(
                content=content,
                message_type="outgoing",
                private=True,
                additional_attributes=mcp_via_attributes(ctx),
            ),
            user_id=ctx.user.id,
        )
        return _present(msg)


__all__ = ["mcp_via_attributes", "register", "replies_as_drafts", "save_conversation_draft"]
