"""Campaign CRUD service.

Ported from:
  reference/chatwoot/app/controllers/api/v1/accounts/campaigns_controller.rb
  reference/chatwoot/app/models/campaign.rb
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func as sa_func
from sqlalchemy import or_
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.campaigns.models import (
    CAMPAIGN_TYPE_ONE_OFF,
    Campaign,
    campaign_type_from_str,
)
from app.domains.conversations.models import (
    Conversation,
    Message,
    message_status_to_str,
)
from app.domains.inboxes.models import Inbox
from app.domains.polls.service import poll_template_params


async def _next_display_id(
    session: AsyncSession, *, account_id: int
) -> int:
    """Per-account sequential display_id — 1, 2, 3 .. matches the
    Postgres BEFORE INSERT trigger Chatwoot ships for the column.

    Computed here as ``MAX(display_id) + 1`` filtered by account. Two
    races within the same account would result in a UNIQUE violation
    if a constraint existed; v4.13.0 has none, so we mirror.
    """
    stmt = select(sa_func.coalesce(sa_func.max(Campaign.display_id), 0)).where(
        Campaign.account_id == account_id
    )
    current = int((await session.exec(stmt)).one() or 0)
    return current + 1


async def _validate_inbox(
    session: AsyncSession, *, account_id: int, inbox_id: Any
) -> Inbox:
    if not isinstance(inbox_id, int):
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "inbox_id is required"},
        )
    inbox = (
        await session.exec(
            select(Inbox).where(
                Inbox.id == inbox_id, Inbox.account_id == account_id
            )
        )
    ).first()
    if inbox is None:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Inbox does not belong to the account"},
        )
    return inbox


async def list_campaigns(
    session: AsyncSession, *, account_id: int
) -> list[Campaign]:
    return list(
        (
            await session.exec(
                select(Campaign)
                .where(Campaign.account_id == account_id)
                .order_by(Campaign.id.asc())
            )
        ).all()
    )


async def fetch_campaign_by_display_id(
    session: AsyncSession, *, account_id: int, display_id: int
) -> Campaign | None:
    return (
        await session.exec(
            select(Campaign).where(
                Campaign.account_id == account_id,
                Campaign.display_id == display_id,
            )
        )
    ).first()


async def create_campaign(
    session: AsyncSession,
    *,
    account_id: int,
    payload: dict[str, Any],
) -> Campaign:
    title = (payload.get("title") or "").strip()
    if not title:
        raise ChatwootHTTPException(
            status_code=422, detail={"message": "Title can't be blank"}
        )
    message = (payload.get("message") or "").strip()
    if not message:
        raise ChatwootHTTPException(
            status_code=422, detail={"message": "Message can't be blank"}
        )
    await _validate_inbox(
        session, account_id=account_id, inbox_id=payload.get("inbox_id")
    )

    raw_type = payload.get("campaign_type")
    if raw_type is None:
        ctype = 0
    elif isinstance(raw_type, str):
        ctype = campaign_type_from_str(raw_type)
    elif isinstance(raw_type, int):
        ctype = raw_type
    else:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "campaign_type is invalid"},
        )

    scheduled_at = payload.get("scheduled_at")
    if scheduled_at is not None and not isinstance(scheduled_at, datetime):
        try:
            scheduled_at = datetime.fromisoformat(
                str(scheduled_at).replace("Z", "+00:00")
            )
        except (TypeError, ValueError) as exc:
            raise ChatwootHTTPException(
                status_code=422,
                detail={"message": "scheduled_at is invalid"},
            ) from exc

    audience = payload.get("audience") or []
    if not isinstance(audience, list):
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "audience must be an array"},
        )

    trigger_rules = payload.get("trigger_rules") or {}
    if not isinstance(trigger_rules, dict):
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "trigger_rules must be an object"},
        )

    display_id = await _next_display_id(
        session, account_id=account_id
    )
    campaign = Campaign(
        display_id=display_id,
        account_id=account_id,
        inbox_id=payload["inbox_id"],
        title=title,
        description=payload.get("description"),
        message=message,
        sender_id=payload.get("sender_id"),
        enabled=(
            bool(payload.get("enabled"))
            if "enabled" in payload
            else True
        ),
        trigger_rules=trigger_rules,
        campaign_type=ctype,
        campaign_status=0,
        audience=audience,
        scheduled_at=scheduled_at,
        trigger_only_during_business_hours=bool(
            payload.get("trigger_only_during_business_hours", False)
        ),
        template_params=await poll_template_params(
            session,
            account_id=account_id,
            inbox_id=payload["inbox_id"],
            template_params=payload.get("template_params"),
        ),
    )
    session.add(campaign)
    await session.flush()
    await session.refresh(campaign)
    return campaign


async def update_campaign(
    session: AsyncSession,
    *,
    campaign: Campaign,
    payload: dict[str, Any],
) -> Campaign:
    """Mirror Rails ``prevent_completed_campaign_from_update``:
    completed campaigns are immutable except via destroy."""
    from app.domains.campaigns.models import CAMPAIGN_STATUS_COMPLETED

    if campaign.campaign_status == CAMPAIGN_STATUS_COMPLETED:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "Completed campaign cannot be updated"},
        )

    if "title" in payload:
        new_title = (payload.get("title") or "").strip()
        if not new_title:
            raise ChatwootHTTPException(
                status_code=422,
                detail={"message": "Title can't be blank"},
            )
        campaign.title = new_title
    if "message" in payload:
        new_message = (payload.get("message") or "").strip()
        if not new_message:
            raise ChatwootHTTPException(
                status_code=422,
                detail={"message": "Message can't be blank"},
            )
        campaign.message = new_message
    if "description" in payload:
        campaign.description = payload.get("description")
    if "enabled" in payload:
        campaign.enabled = bool(payload.get("enabled"))
    if "trigger_only_during_business_hours" in payload:
        campaign.trigger_only_during_business_hours = bool(
            payload.get("trigger_only_during_business_hours")
        )
    if "audience" in payload:
        raw = payload.get("audience") or []
        if not isinstance(raw, list):
            raise ChatwootHTTPException(
                status_code=422,
                detail={"message": "audience must be an array"},
            )
        campaign.audience = raw
    if "trigger_rules" in payload:
        raw = payload.get("trigger_rules") or {}
        if not isinstance(raw, dict):
            raise ChatwootHTTPException(
                status_code=422,
                detail={"message": "trigger_rules must be an object"},
            )
        campaign.trigger_rules = raw
    if "template_params" in payload:
        campaign.template_params = await poll_template_params(
            session,
            account_id=campaign.account_id,
            inbox_id=campaign.inbox_id,
            template_params=payload.get("template_params"),
        )
    if "scheduled_at" in payload:
        raw = payload.get("scheduled_at")
        if raw is None:
            campaign.scheduled_at = None
        elif isinstance(raw, datetime):
            campaign.scheduled_at = raw
        else:
            try:
                campaign.scheduled_at = datetime.fromisoformat(
                    str(raw).replace("Z", "+00:00")
                )
            except (TypeError, ValueError) as exc:
                raise ChatwootHTTPException(
                    status_code=422,
                    detail={"message": "scheduled_at is invalid"},
                ) from exc
    session.add(campaign)
    await session.flush()
    await session.refresh(campaign)
    return campaign


async def destroy_campaign(
    session: AsyncSession, *, campaign: Campaign
) -> None:
    await session.delete(campaign)
    await session.flush()


async def resolve_audience_contact_ids(
    session: AsyncSession, *, campaign: Campaign
) -> list[int]:
    """Who a one-off campaign goes to: its audience minus the blocked
    contacts and the ones that asked for no campaigns."""
    ids = await _audience_contact_ids(session, campaign=campaign)
    left_out = await _left_out(session, account_id=campaign.account_id, ids=ids)
    return [i for i in ids if i not in left_out]


async def audience_summary(
    session: AsyncSession, *, account_id: int, inbox_id: int, audience: list[Any]
) -> dict[str, int]:
    """For the campaign form: how many it reaches and how many stay out."""
    probe = Campaign(account_id=account_id, inbox_id=inbox_id, audience=audience, title="")
    ids = await _audience_contact_ids(session, campaign=probe)
    left_out = await _left_out(session, account_id=account_id, ids=ids)
    blocked = sum(1 for why in left_out.values() if why == "blocked")
    return {
        "recipients": len(ids) - len(left_out),
        "blocked": blocked,
        "opted_out": len(left_out) - blocked,
    }


async def _left_out(
    session: AsyncSession, *, account_id: int, ids: list[int]
) -> dict[int, str]:
    """``{contact_id: "blocked" | "opted_out"}`` among ``ids``."""
    from app.domains.contacts.models import Contact

    if not ids:
        return {}
    rows = (
        await session.exec(
            select(Contact.id, Contact.blocked, Contact.campaigns_opted_out_at).where(
                Contact.account_id == account_id,
                col(Contact.id).in_(ids),
                or_(
                    col(Contact.blocked).is_(True),
                    col(Contact.campaigns_opted_out_at).is_not(None),
                ),
            )
        )
    ).all()
    return {cid: "blocked" if blocked else "opted_out" for cid, blocked, _ in rows}


async def _audience_contact_ids(
    session: AsyncSession, *, campaign: Campaign
) -> list[int]:
    """The audience, without repeats, in audience order:

    * ``{type: "Contact", id}`` — that contact;
    * ``{type: "Label", id}`` — contacts with a conversation carrying that
      label (labels live on conversations, not on contacts);
    * ``{type: "Inbox"}`` — everyone who has written to the campaign's
      inbox (for WhatsApp: every contact of that number).
    """
    from app.domains.contacts.models import Contact, ContactInbox
    from app.domains.labels.models import Label

    ids: list[int] = []
    seen: set[int] = set()

    def add(contact_id: Any) -> None:
        if isinstance(contact_id, int) and contact_id not in seen:
            seen.add(contact_id)
            ids.append(contact_id)

    for entry in campaign.audience or []:
        if not isinstance(entry, dict):
            continue
        kind = entry.get("type")
        if kind == "Contact":
            add(entry.get("id"))
        elif kind == "Label":
            label = await session.get(Label, entry.get("id"))
            if label is None or label.account_id != campaign.account_id:
                continue
            rows = (
                await session.exec(
                    select(Conversation.contact_id, Conversation.cached_label_list).where(
                        Conversation.account_id == campaign.account_id,
                        Conversation.cached_label_list.ilike(f"%{label.title}%"),  # type: ignore[union-attr]
                    )
                )
            ).all()
            for contact_id, csv in rows:
                titles = {t.strip() for t in (csv or "").split(",")}
                if label.title in titles:
                    add(contact_id)
        elif kind == "Inbox":
            rows = (
                await session.exec(
                    select(ContactInbox.contact_id)
                    .join(Contact, Contact.id == ContactInbox.contact_id)  # type: ignore[arg-type]
                    .where(
                        ContactInbox.inbox_id == campaign.inbox_id,
                        Contact.account_id == campaign.account_id,
                    )
                    .order_by(ContactInbox.id)  # type: ignore[arg-type]
                )
            ).all()
            for contact_id in rows:
                add(contact_id)
    return ids


async def campaign_recipients(
    session: AsyncSession, *, campaign: Campaign
) -> list[dict[str, Any]]:
    """One row per contact the campaign messaged: name, phone, delivery
    state and, when it failed, why (Meta's error)."""
    from app.domains.contacts.models import Contact

    rows = (
        await session.exec(
            select(Message, Conversation.display_id, Contact.id, Contact.name, Contact.phone_number)
            .join(Conversation, Conversation.id == Message.conversation_id)  # type: ignore[arg-type]
            .join(Contact, Contact.id == Conversation.contact_id)  # type: ignore[arg-type]
            .where(
                Message.account_id == campaign.account_id,
                Message.additional_attributes["campaign_id"].astext  # type: ignore[index]
                == str(campaign.id),
            )
            .order_by(Message.id)  # type: ignore[arg-type]
        )
    ).all()
    out: list[dict[str, Any]] = []
    for message, conv_display_id, contact_id, name, phone in rows:
        attrs = message.content_attributes if isinstance(message.content_attributes, dict) else {}
        out.append(
            {
                "contact_id": contact_id,
                "name": name,
                "phone_number": phone,
                "conversation_id": conv_display_id,
                "status": message_status_to_str(message.status),
                "error": attrs.get("external_error"),
                "sent_at": int(message.created_at.timestamp()) if message.created_at else None,
            }
        )
    return out


async def campaign_analytics(
    session: AsyncSession, *, campaign: Campaign
) -> dict[str, Any]:
    """Delivery metrics for one campaign.

    Not a Chatwoot port (v4.13 ships no campaign-reports API) — a
    value-add surface over two things the campaign builder writes: the
    ``conversations.campaign_id`` column (one row per recipient reached)
    and the ``messages.additional_attributes['campaign_id']`` stamp on
    each outgoing campaign message (whose ``status`` carries the
    sent/delivered/read/failed delivery state).
    """
    conversations_count = (
        await session.exec(
            select(sa_func.count())
            .select_from(Conversation)
            .where(
                Conversation.account_id == campaign.account_id,
                Conversation.campaign_id == campaign.id,
            )
        )
    ).one()
    rows = (
        await session.exec(
            select(Message.status, sa_func.count())
            .where(
                Message.account_id == campaign.account_id,
                Message.additional_attributes["campaign_id"].astext
                == str(campaign.id),
            )
            .group_by(Message.status)  # type: ignore[arg-type]
        )
    ).all()
    delivery = {"sent": 0, "delivered": 0, "read": 0, "failed": 0}
    for status_int, count in rows:
        delivery[message_status_to_str(status_int)] = count
    from app.domains.campaigns.replies import campaign_replies

    return {
        "campaign_id": campaign.display_id,
        "audience_count": len(campaign.audience or []),
        "conversations_count": conversations_count,
        "messages_count": sum(delivery.values()),
        "delivery": delivery,
        # F18: who answered it, and how fast.
        "replies": await campaign_replies(session, campaign),
    }


__all__ = [
    "CAMPAIGN_TYPE_ONE_OFF",
    "audience_summary",
    "campaign_analytics",
    "campaign_recipients",
    "create_campaign",
    "destroy_campaign",
    "fetch_campaign_by_display_id",
    "list_campaigns",
    "resolve_audience_contact_ids",
    "update_campaign",
]
