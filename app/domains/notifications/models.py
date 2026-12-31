"""Notification + NotificationSetting.

Ports:
  reference/chatwoot/app/models/notification.rb
  reference/chatwoot/app/models/notification_setting.rb

Wire-shape notes:

* Chatwoot stores ``notification_type`` as an integer enum +
  ``primary_actor_type`` / ``primary_actor_id`` (polymorphic). We
  mirror exactly so the API body matches.
* Settings store ``email_flags`` / ``push_flags`` as bit-packed
  integers on Chatwoot. We swap that for two JSONB arrays of
  type-name strings — cleaner in Python, same observable behaviour
  on the wire when the API surfaces ``selected_email_flags`` /
  ``selected_push_flags`` lists.

Scope (Phase v2.5):

* ``conversation_creation``       — new conversation lands in an inbox I'm a member of
* ``conversation_assignment``     — a conversation gets assigned to me
* ``assigned_conversation_new_message`` — new incoming message on a conversation assigned to me

Deferred:

* ``conversation_mention``        — needs a mention parser on messages
* SLA-missed notifications        — SLA not ported yet (PLAN.parity-review §7)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlmodel import Field

from app.core.base_model import TimestampMixin

# --- notification_type int enum (Chatwoot-parity ordering) -------------
NOTIFICATION_TYPE_CONVERSATION_CREATION = 1
NOTIFICATION_TYPE_CONVERSATION_ASSIGNMENT = 2
NOTIFICATION_TYPE_ASSIGNED_CONVERSATION_NEW_MESSAGE = 3
NOTIFICATION_TYPE_CONVERSATION_MENTION = 4
NOTIFICATION_TYPE_PARTICIPATING_CONVERSATION_NEW_MESSAGE = 5
NOTIFICATION_TYPE_SLA_MISSED_FIRST_RESPONSE = 6
NOTIFICATION_TYPE_SLA_MISSED_NEXT_RESPONSE = 7
NOTIFICATION_TYPE_SLA_MISSED_RESOLUTION = 8
# AloStudio: the bot (Meta Business Agent or an agent bot) handed the
# conversation to the team.
NOTIFICATION_TYPE_CONVERSATION_BOT_HANDOFF = 9
# AloStudio (F11): a CRM task or activity fell due; primary actor ``CrmActivity``.
NOTIFICATION_TYPE_CRM_ACTIVITY_DUE = 10
# AloStudio (F6): a monthly spend cap reached 80 % or 100 %; actor ``UsageLimit``.
NOTIFICATION_TYPE_USAGE_LIMIT = 11
# AloStudio (F18): today's conversations are far above or below the hourly
# forecast; actor ``Account``, ``meta.direction`` is "spike" or "drop".
NOTIFICATION_TYPE_CONVERSATION_VOLUME = 12
# AloStudio (F19): the data export an administrator asked for is ready or
# failed; actor ``DataExport``, ``meta.status`` is "ready" or "failed".
NOTIFICATION_TYPE_DATA_EXPORT = 13
# AloStudio (F5): a message the user scheduled did not go out; actor
# ``Conversation``, ``meta.reason`` is "window_closed" or "send_failed".
NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED = 14
# AloStudio (F5): a WhatsApp number got worse or recovered on Meta (quality,
# the portfolio's daily limit, or whether it can send); actor ``Inbox``,
# ``meta.kind`` says which (``quality_down``, ``limit_up``, ``send_blocked``…).
NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH = 15
# AloStudio: the AI took a complaint (CRM → Reclamos); actor ``Complaint``,
# ``meta.title`` is its code and subject.
NOTIFICATION_TYPE_COMPLAINT_CREATED = 16
# AloStudio: a post an outside assistant left waits for a person, who approves
# each YouTube video; actor ``Publication``, ``meta.title`` is its title.
NOTIFICATION_TYPE_PUBLICATION_APPROVAL = 17
# AloStudio: an outgoing webhook didn't take an event after every retry; actor
# ``Webhook``, ``meta.title`` is its name (or host) and what it answered.
NOTIFICATION_TYPE_WEBHOOK_FAILED = 18

_NOTIFICATION_TYPE_INT_TO_STR: dict[int, str] = {
    NOTIFICATION_TYPE_CONVERSATION_CREATION: "conversation_creation",
    NOTIFICATION_TYPE_CONVERSATION_ASSIGNMENT: "conversation_assignment",
    NOTIFICATION_TYPE_ASSIGNED_CONVERSATION_NEW_MESSAGE: "assigned_conversation_new_message",
    NOTIFICATION_TYPE_CONVERSATION_MENTION: "conversation_mention",
    NOTIFICATION_TYPE_PARTICIPATING_CONVERSATION_NEW_MESSAGE: "participating_conversation_new_message",
    NOTIFICATION_TYPE_SLA_MISSED_FIRST_RESPONSE: "sla_missed_first_response",
    NOTIFICATION_TYPE_SLA_MISSED_NEXT_RESPONSE: "sla_missed_next_response",
    NOTIFICATION_TYPE_SLA_MISSED_RESOLUTION: "sla_missed_resolution",
    NOTIFICATION_TYPE_CONVERSATION_BOT_HANDOFF: "conversation_bot_handoff",
    NOTIFICATION_TYPE_CRM_ACTIVITY_DUE: "crm_activity_due",
    NOTIFICATION_TYPE_USAGE_LIMIT: "usage_limit",
    NOTIFICATION_TYPE_CONVERSATION_VOLUME: "conversation_volume",
    NOTIFICATION_TYPE_DATA_EXPORT: "data_export",
    NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED: "scheduled_message_failed",
    NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH: "whatsapp_number_health",
    NOTIFICATION_TYPE_COMPLAINT_CREATED: "complaint_created",
    NOTIFICATION_TYPE_PUBLICATION_APPROVAL: "publication_approval",
    NOTIFICATION_TYPE_WEBHOOK_FAILED: "webhook_failed",
}
_NOTIFICATION_TYPE_STR_TO_INT: dict[str, int] = {
    v: k for k, v in _NOTIFICATION_TYPE_INT_TO_STR.items()
}


def notification_type_to_str(value: int | None) -> str:
    if value is None:
        return ""
    return _NOTIFICATION_TYPE_INT_TO_STR.get(value, "")


# --- Notification ------------------------------------------------------
class Notification(TimestampMixin, table=True):
    __tablename__ = "notifications"

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    user_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )

    notification_type: int = Field(
        sa_column=Column(Integer, nullable=False),
    )

    # Polymorphic primary actor (today only "Conversation" — see
    # ``Notification::PRIMARY_ACTORS`` upstream).
    primary_actor_type: str = Field(
        sa_column=Column(String, nullable=False),
    )
    primary_actor_id: int = Field(
        sa_column=Column(BigInteger, nullable=False),
    )

    # Polymorphic secondary actor (e.g. the Message that triggered an
    # ``assigned_conversation_new_message``).
    secondary_actor_type: str | None = Field(
        default=None, sa_column=Column(String, nullable=True)
    )
    secondary_actor_id: int | None = Field(
        default=None, sa_column=Column(BigInteger, nullable=True)
    )

    read_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=False), nullable=True)
    )
    snoozed_until: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=False), nullable=True)
    )
    last_activity_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=False), nullable=True, index=True),
    )
    meta: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=True, server_default="{}"),
    )


# --- NotificationSetting ----------------------------------------------
class NotificationSetting(TimestampMixin, table=True):
    __tablename__ = "notification_settings"
    __table_args__ = (
        UniqueConstraint(
            "account_id", "user_id", name="by_account_user"
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    account_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    user_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )

    # Two JSONB arrays of notification-type-strings the user is
    # subscribed to. Cleaner than Chatwoot's bit-packed integers
    # while preserving the same observable behaviour.
    email_subscriptions: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    push_subscriptions: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    # WhatsApp is opt-in: each send is a paid Meta template. The number is
    # digits only, with country code (E.164 without the "+").
    whatsapp_subscriptions: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    whatsapp_number: str | None = Field(
        default=None, sa_column=Column(String, nullable=True)
    )
    # The person's own chat with the notices bot (``telegram.py``); empty
    # until they connect it.
    telegram_subscriptions: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    telegram_chat_id: str | None = Field(
        default=None, sa_column=Column(String, nullable=True)
    )


# ---------------------------------------------------------------------------
# NotificationSubscription — a registered browser Push API endpoint
# ---------------------------------------------------------------------------
NOTIFICATION_SUBSCRIPTION_BROWSER_PUSH = 1
NOTIFICATION_SUBSCRIPTION_FCM = 2


class NotificationSubscription(TimestampMixin, table=True):
    """A push endpoint the user's browser registered (RFC 8291 web push).

    Ported from ``reference/chatwoot/app/models/notification_subscription.rb``.
    ``identifier`` is the (unique) push endpoint URL; ``subscription_attributes``
    holds the full browser ``PushSubscription`` JSON
    (``{endpoint, keys: {p256dh, auth}}``). We only implement
    ``browser_push`` (type 1); FCM (2) stays unported.
    """

    __tablename__ = "notification_subscriptions"

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    user_id: int = Field(
        sa_column=Column(
            BigInteger,
            ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    identifier: str = Field(
        sa_column=Column(String, nullable=False, unique=True),
    )
    subscription_type: int = Field(
        default=NOTIFICATION_SUBSCRIPTION_BROWSER_PUSH,
        sa_column=Column(
            Integer,
            nullable=False,
            server_default=str(NOTIFICATION_SUBSCRIPTION_BROWSER_PUSH),
        ),
    )
    subscription_attributes: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False),
    )


__all__ = [
    "NOTIFICATION_SUBSCRIPTION_BROWSER_PUSH",
    "NOTIFICATION_SUBSCRIPTION_FCM",
    "NOTIFICATION_TYPE_ASSIGNED_CONVERSATION_NEW_MESSAGE",
    "NOTIFICATION_TYPE_COMPLAINT_CREATED",
    "NOTIFICATION_TYPE_CONVERSATION_ASSIGNMENT",
    "NOTIFICATION_TYPE_CONVERSATION_BOT_HANDOFF",
    "NOTIFICATION_TYPE_CONVERSATION_CREATION",
    "NOTIFICATION_TYPE_CONVERSATION_MENTION",
    "NOTIFICATION_TYPE_CONVERSATION_VOLUME",
    "NOTIFICATION_TYPE_CRM_ACTIVITY_DUE",
    "NOTIFICATION_TYPE_DATA_EXPORT",
    "NOTIFICATION_TYPE_PARTICIPATING_CONVERSATION_NEW_MESSAGE",
    "NOTIFICATION_TYPE_PUBLICATION_APPROVAL",
    "NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED",
    "NOTIFICATION_TYPE_SLA_MISSED_FIRST_RESPONSE",
    "NOTIFICATION_TYPE_SLA_MISSED_NEXT_RESPONSE",
    "NOTIFICATION_TYPE_SLA_MISSED_RESOLUTION",
    "NOTIFICATION_TYPE_WEBHOOK_FAILED",
    "NOTIFICATION_TYPE_WHATSAPP_NUMBER_HEALTH",
    "Notification",
    "NotificationSetting",
    "NotificationSubscription",
    "notification_type_to_str",
]
