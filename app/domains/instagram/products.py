"""Products from the Meta catalogue in an Instagram chat (F21, step 10).

The same products WhatsApp sends (:mod:`app.domains.whatsapp.catalog`),
as Meta's *product template*: one card per product, up to 10, drawn by
Instagram from the catalogue itself. The template names products by
Meta's own id, not our ``retailer_id``, so they are looked up in the
catalogue when the message is built. It only works when the catalogue is
connected to the Instagram account (Commerce Manager); otherwise Meta
refuses the send and the message shows why.
"""

from __future__ import annotations

import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context
from app.core.errors import ChatwootHTTPException
from app.domains.conversations.presenters import present_message_create
from app.domains.conversations.service import MessageBuilderParams, create_message
from app.domains.inboxes.models import Inbox

log = logging.getLogger(__name__)

KEY = "instagram_products"
MAX_ITEMS = 10


def _unprocessable(message: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=422, detail={"message": message})


async def meta_ids(
    session: AsyncSession, account_id: int, retailer_ids: list[str]
) -> dict[str, str]:
    """``{retailer_id: Meta's product id}`` from the account's catalogue."""
    from app.domains.crm.meta_catalog import CatalogError, _graph, get_link

    hook = await get_link(session, account_id)
    catalog_id = (hook.settings or {}).get("catalog_id") if hook else None
    if hook is None or not catalog_id or not hook.access_token:
        return {}
    try:
        body = await _graph(
            "GET",
            f"{catalog_id}/products",
            token=hook.access_token,
            params={
                "fields": "id,retailer_id",
                "filter": json.dumps({"retailer_id": {"is_any": retailer_ids}}),
                "limit": str(len(retailer_ids)),
            },
        )
    except CatalogError as exc:
        log.warning("instagram.products.lookup_failed code=%s", exc.code)
        raise _unprocessable("No se pudo leer el catálogo de Meta. Probá de nuevo.") from exc
    return {
        str(row.get("retailer_id")): str(row.get("id"))
        for row in body.get("data") or []
        if isinstance(row, dict) and row.get("id") and row.get("retailer_id")
    }


def for_meta(spec: dict[str, Any]) -> dict[str, Any] | None:
    """Meta's ``message`` for the product template, or None."""
    elements = [{"id": str(i["meta_id"])} for i in spec.get("items") or [] if i.get("meta_id")]
    if not elements:
        return None
    return {
        "attachment": {
            "type": "template",
            "payload": {"template_type": "product", "elements": elements[:MAX_ITEMS]},
        }
    }


router = APIRouter(prefix="/api/v1/accounts/{account_id}", tags=["instagram"])


class SendBody(BaseModel):
    product_ids: list[int]
    body: str | None = None


@router.post("/conversations/{display_id}/instagram/products")
async def send_products(
    display_id: Annotated[int, Path()],
    payload: SendBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    from app.domains.conversations.router import _load_conversation_by_display_id
    from app.domains.whatsapp.catalog import PRODUCTS_KEY, build_products_message

    assert ctx.account.id is not None
    conv = await _load_conversation_by_display_id(session, ctx=ctx, display_id=display_id)
    inbox = await session.get(Inbox, conv.inbox_id)
    if inbox is None or inbox.channel_type != "Channel::Instagram":
        raise _unprocessable("Este envío es para conversaciones de Instagram.")
    if len(set(payload.product_ids)) > MAX_ITEMS:
        raise _unprocessable(f"Instagram muestra hasta {MAX_ITEMS} productos por mensaje.")
    content, attrs = await build_products_message(
        session,
        account_id=ctx.account.id,
        product_ids=payload.product_ids,
        body=payload.body,
        header=None,
    )
    spec = attrs.pop(PRODUCTS_KEY)
    ids = await meta_ids(session, ctx.account.id, [i["retailer_id"] for i in spec["items"]])
    missing = [i["name"] for i in spec["items"] if i["retailer_id"] not in ids]
    if missing:
        raise _unprocessable(
            "Meta todavía no tiene en el catálogo: "
            + ", ".join(missing)
            + ". Sincronizalo en CRM → Productos."
        )
    for item in spec["items"]:
        item["meta_id"] = ids[item["retailer_id"]]
    msg = await create_message(
        session,
        conversation=conv,
        params=MessageBuilderParams(
            content=content, message_type="outgoing", content_attributes={KEY: spec}
        ),
        user_id=ctx.user.id,
    )
    out = present_message_create(msg, echo_id=None)
    await session.commit()
    return out


__all__ = ["KEY", "MAX_ITEMS", "for_meta", "meta_ids", "router"]
