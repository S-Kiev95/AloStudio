"""F5 — messages scheduled in a conversation: the composer's routes, the
WhatsApp 24 h window they respect, and the worker that sends them."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.core.i18n import t
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.ai_agent.models import MODE_SHADOW, STATUS_EDITED, STATUS_SUGGESTED, AiReply
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import (
    MESSAGE_STATUS_FAILED,
    MESSAGE_TYPE_ACTIVITY,
    MESSAGE_TYPE_INCOMING,
    Message,
)
from app.domains.conversations.service import ConversationBuilderParams, create_conversation
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD, InboxMember
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.notifications.models import (
    NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED,
    Notification,
)
from app.domains.scheduled_messages import service as svc
from app.domains.scheduled_messages.models import (
    ERROR_SEND_FAILED,
    ERROR_WINDOW_CLOSED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENDING,
    STATUS_SENT,
    ScheduledMessage,
)
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.domains.users.models import ACCOUNT_USER_ROLE_AGENT, AccountUser
from app.main import app
from app.workers import scheduled_messages as worker
from app.workers.scheduler import WorkerSettings

pytestmark = pytest.mark.integration

TEMPLATE = {"name": "recordatorio", "language": "es", "processed_params": {"body": {"1": "Ana"}}}
# The number's approved templates, as Meta lists them.
APPROVED = {
    "id": "1",
    "name": "recordatorio",
    "language": "es",
    "status": "APPROVED",
    "category": "UTILITY",
    "components": [{"type": "BODY", "text": "Hola {{1}}"}],
}


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def outbound(monkeypatch) -> list[dict[str, Any]]:
    """What went to WhatsApp, instead of Meta."""
    sent: list[dict[str, Any]] = []

    async def _record(session, *, message, conversation) -> None:
        sent.append(
            {
                "content": message.content,
                "template": (message.additional_attributes or {}).get("template_params"),
            }
        )

    monkeypatch.setattr("app.domains.conversations.service._maybe_send_outbound_whatsapp", _record)
    return sent


async def _owner(db_session, suffix: str):
    return await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@programados.example.com",
            account_name=f"Programados{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()


async def _headers(db_session, user) -> dict[str, str]:
    headers, new_tokens = create_new_auth_token(user_tokens=user.tokens, uid=user.uid)
    user.tokens = new_tokens
    db_session.add(user)
    await db_session.flush()
    return headers.as_response_headers()


async def _world(db_session, suffix: str, *, wrote_hours_ago: float | None = 1) -> dict[str, Any]:
    owner = await _owner(db_session, suffix)
    built = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=owner.account,
            name="WA",
            channel_type="whatsapp",
            channel_params={
                "phone_number": f"+5985{abs(hash(suffix)) % 10**7:07d}",
                "provider": WHATSAPP_PROVIDER_CLOUD,
                "provider_config": {
                    "api_key": "tok",
                    "phone_number_id": f"pn{suffix}",
                    "business_account_id": "WABA-1",
                },
            },
        ),
    ).perform()
    built.channel.message_templates = [APPROVED]
    db_session.add(built.channel)
    inbox = built.inbox
    contact = Contact(account_id=owner.account.id, name="Ana", phone_number="+59899111333")
    db_session.add(contact)
    await db_session.flush()
    contact_inbox = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="59899111333"
    ).perform()
    conv = await create_conversation(
        db_session, contact_inbox=contact_inbox, params=ConversationBuilderParams()
    )
    incoming = None
    if wrote_hours_ago is not None:
        incoming = Message(
            account_id=owner.account.id,
            inbox_id=inbox.id,
            conversation_id=conv.id,
            message_type=MESSAGE_TYPE_INCOMING,
            content="hola",
            created_at=datetime.now(UTC) - timedelta(hours=wrote_hours_ago),
        )
        db_session.add(incoming)
        await db_session.flush()
    return {
        "owner": owner,
        "inbox": inbox,
        "conv": conv,
        "incoming": incoming,
        "headers": await _headers(db_session, owner.user),
        "url": (
            f"/api/v1/accounts/{owner.account.id}/conversations/{conv.display_id}"
            "/scheduled_messages"
        ),
    }


async def _agent(db_session, world, suffix: str, *, in_inbox: bool) -> tuple[Any, dict[str, str]]:
    """Another person of the account, in the conversation's inbox or not."""
    user = (await _owner(db_session, suffix)).user
    db_session.add(
        AccountUser(
            account_id=world["owner"].account.id, user_id=user.id, role=ACCOUNT_USER_ROLE_AGENT
        )
    )
    if in_inbox:
        db_session.add(InboxMember(inbox_id=world["inbox"].id, user_id=user.id))
    await db_session.flush()
    return user, await _headers(db_session, user)


def _in(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


async def _due(db_session, world, *, template: dict[str, Any] | None = None) -> ScheduledMessage:
    """One whose time came a minute ago (written straight: the routes only
    take future times)."""
    row = ScheduledMessage(
        account_id=world["owner"].account.id,
        conversation_id=world["conv"].id,
        user_id=world["owner"].user.id,
        content="Te escribo por tu turno",
        template_params=template,
        scheduled_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db_session.add(row)
    await db_session.flush()
    return row


async def _activities(db_session, world) -> list[str | None]:
    rows = await db_session.exec(
        select(Message).where(
            Message.conversation_id == world["conv"].id,
            Message.message_type == MESSAGE_TYPE_ACTIVITY,
        )
    )
    return [m.content for m in rows.all()]


async def test_schedule_change_and_cancel(client, db_session):
    world = await _world(db_session, "-crud")
    url, headers = world["url"], world["headers"]

    created = await client.post(
        url, json={"content": "¿Seguís interesado?", "scheduled_at": _in(hours=2)}, headers=headers
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert (body["content"], body["status"], body["template_name"]) == (
        "¿Seguís interesado?",
        STATUS_PENDING,
        None,
    )
    assert body["user_id"] == world["owner"].user.id
    assert body["scheduled_at"] > int(datetime.now(UTC).timestamp())

    # Someone else of the inbox changes it: it goes out as theirs.
    helper, helper_headers = await _agent(db_session, world, "-crud-helper", in_inbox=True)
    moved = await client.patch(
        f"{url}/{body['id']}",
        json={"content": "¿Te sigue interesando?", "scheduled_at": _in(hours=3)},
        headers=helper_headers,
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["content"] == "¿Te sigue interesando?"
    assert moved.json()["scheduled_at"] > body["scheduled_at"]
    assert moved.json()["user_id"] == helper.id

    listed = (await client.get(url, headers=headers)).json()["payload"]
    assert [m["id"] for m in listed] == [body["id"]]

    assert (await client.delete(f"{url}/{body['id']}", headers=headers)).status_code == 200
    assert (await client.get(url, headers=headers)).json()["payload"] == []
    assert (await client.delete(f"{url}/{body['id']}", headers=headers)).status_code == 404


async def test_only_who_can_see_the_conversation(client, db_session):
    world = await _world(db_session, "-perm")
    url = world["url"]
    created = await client.post(
        url, json={"content": "hola", "scheduled_at": _in(hours=1)}, headers=world["headers"]
    )
    scheduled_id = created.json()["id"]

    # A person of the account outside the conversation's inbox: refused.
    _, outsider = await _agent(db_session, world, "-perm-outsider", in_inbox=False)
    assert (await client.get(url, headers=outsider)).status_code == 401
    assert (
        await client.post(
            url, json={"content": "x", "scheduled_at": _in(hours=1)}, headers=outsider
        )
    ).status_code == 401
    assert (
        await client.patch(f"{url}/{scheduled_id}", json={"content": "x"}, headers=outsider)
    ).status_code == 401
    assert (await client.delete(f"{url}/{scheduled_id}", headers=outsider)).status_code == 401

    # Another account: not found, and its own conversation can't reach it.
    other = await _world(db_session, "-perm-other")
    assert (await client.get(url, headers=other["headers"])).status_code == 404
    assert (
        await client.patch(
            f"{other['url']}/{scheduled_id}", json={"content": "x"}, headers=other["headers"]
        )
    ).status_code == 404
    assert (
        await client.delete(f"{other['url']}/{scheduled_id}", headers=other["headers"])
    ).status_code == 404
    listed = (await client.get(url, headers=world["headers"])).json()["payload"]
    assert [(m["id"], m["content"]) for m in listed] == [(scheduled_id, "hola")]


async def test_free_text_only_until_the_window_closes(client, db_session):
    world = await _world(db_session, "-window", wrote_hours_ago=20)
    url, headers = world["url"], world["headers"]

    # The window closes in 4 h; text is taken until 5 minutes before.
    late = await client.post(
        url, json={"content": "hola", "scheduled_at": _in(hours=3, minutes=57)}, headers=headers
    )
    assert (late.status_code, late.json()["code"]) == (422, "scheduled_messages.window_closed")
    in_time = await client.post(
        url, json={"content": "hola", "scheduled_at": _in(hours=3, minutes=50)}, headers=headers
    )
    assert in_time.status_code == 200, in_time.text
    template = await client.post(
        url,
        json={"content": "Hola Ana", "scheduled_at": _in(days=3), "template_params": TEMPLATE},
        headers=headers,
    )
    assert template.status_code == 200, template.text
    assert template.json()["template_name"] == "recordatorio"
    # One the number doesn't have approved would go out as text.
    unknown = await client.post(
        url,
        json={
            "content": "Hola Ana",
            "scheduled_at": _in(days=3),
            "template_params": {**TEMPLATE, "name": "otra"},
        },
        headers=headers,
    )
    assert unknown.json()["code"] == "scheduled_messages.window_closed"

    past = await client.post(
        url, json={"content": "hola", "scheduled_at": _in(minutes=-5)}, headers=headers
    )
    assert (past.status_code, past.json()["code"]) == (422, "scheduled_messages.in_past")
    blank = await client.post(
        url, json={"content": "  ", "scheduled_at": _in(hours=1)}, headers=headers
    )
    assert (blank.status_code, blank.json()["code"]) == (422, "scheduled_messages.blank")

    # The conversation says until when, for the composer.
    shown = (await client.get(url.removesuffix("/scheduled_messages"), headers=headers)).json()
    closes_at = world["incoming"].created_at + timedelta(hours=24)
    assert shown["schedule_text_until"] == int((closes_at - svc.SEND_MARGIN).timestamp())
    assert shown["can_reply"] is True


async def test_without_a_message_from_the_contact_only_a_template(client, db_session):
    world = await _world(db_session, "-never", wrote_hours_ago=None)
    url, headers = world["url"], world["headers"]

    text = await client.post(
        url, json={"content": "hola", "scheduled_at": _in(hours=1)}, headers=headers
    )
    assert text.json()["code"] == "scheduled_messages.window_closed"
    template = await client.post(
        url,
        json={"content": "Hola Ana", "scheduled_at": _in(hours=1), "template_params": TEMPLATE},
        headers=headers,
    )
    assert template.status_code == 200, template.text
    shown = (await client.get(url.removesuffix("/scheduled_messages"), headers=headers)).json()
    assert (shown["can_reply"], shown["schedule_text_until"]) == (False, None)


async def test_scheduling_an_ai_suggestion_settles_it(client, db_session):
    world = await _world(db_session, "-ai")
    reply = AiReply(
        account_id=world["owner"].account.id,
        conversation_id=world["conv"].id,
        mode=MODE_SHADOW,
        status=STATUS_SUGGESTED,
        content="Te esperamos el lunes.",
    )
    db_session.add(reply)
    await db_session.flush()

    created = await client.post(
        world["url"],
        json={
            "content": "Te esperamos el lunes a las 9.",
            "scheduled_at": _in(hours=1),
            "ai_reply_id": reply.id,
        },
        headers=world["headers"],
    )

    assert created.status_code == 200, created.text
    await db_session.refresh(reply)
    assert reply.status == STATUS_EDITED


async def test_a_due_one_goes_out_as_its_author(db_session, outbound):
    world = await _world(db_session, "-send")
    row = await _due(db_session, world)
    later = ScheduledMessage(
        account_id=row.account_id,
        conversation_id=row.conversation_id,
        user_id=row.user_id,
        content="después",
        scheduled_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_session.add(later)
    await db_session.flush()

    assert await svc.due_ids(db_session) == [row.id]
    status, notification_id = await svc.send(db_session, row.id)  # type: ignore[arg-type]

    assert (status, notification_id) == (STATUS_SENT, None)
    await db_session.refresh(row)
    assert row.status == STATUS_SENT
    message = await db_session.get(Message, row.message_id)
    assert message is not None
    assert (message.content, message.sender_type, message.sender_id) == (
        "Te escribo por tu turno",
        "User",
        world["owner"].user.id,
    )
    assert (message.content_attributes or {})["scheduled_message_id"] == row.id
    assert outbound == [{"content": "Te escribo por tu turno", "template": None}]
    # Sent once: a second run finds nothing to do.
    assert await svc.due_ids(db_session) == []
    assert await svc.send(db_session, row.id) == (None, None)  # type: ignore[arg-type]


async def test_a_text_whose_window_closed_fails_and_its_author_hears(client, db_session, outbound):
    world = await _world(db_session, "-closed", wrote_hours_ago=25)
    row = await _due(db_session, world)

    status, notification_id = await svc.send(db_session, row.id)  # type: ignore[arg-type]

    assert status == STATUS_FAILED
    assert outbound == []
    await db_session.refresh(row)
    assert (row.status, row.error) == (STATUS_FAILED, ERROR_WINDOW_CLOSED)
    notification = await db_session.get(Notification, notification_id)
    assert notification is not None
    assert (
        notification.notification_type,
        notification.user_id,
        notification.primary_actor_type,
        notification.primary_actor_id,
    ) == (
        NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED,
        world["owner"].user.id,
        "Conversation",
        world["conv"].id,
    )
    assert t("es", "scheduled_messages.activity.window_closed") in await _activities(
        db_session, world
    )

    # It stays above the composer until someone decides: still closed, so
    # moving it as text is refused…
    url, headers = world["url"], world["headers"]
    listed = (await client.get(url, headers=headers)).json()["payload"]
    assert [(m["id"], m["status"], m["error"]) for m in listed] == [
        (row.id, STATUS_FAILED, ERROR_WINDOW_CLOSED)
    ]
    refused = await client.patch(
        f"{url}/{row.id}", json={"scheduled_at": _in(hours=1)}, headers=headers
    )
    assert refused.json()["code"] == "scheduled_messages.window_closed"
    # …until the contact writes again.
    world["incoming"].created_at = datetime.now(UTC) - timedelta(minutes=5)
    db_session.add(world["incoming"])
    await db_session.flush()
    again = await client.patch(
        f"{url}/{row.id}", json={"scheduled_at": _in(hours=1)}, headers=headers
    )
    assert again.status_code == 200, again.text
    assert (again.json()["status"], again.json()["error"]) == (STATUS_PENDING, None)


async def test_a_template_goes_out_after_the_window(db_session, outbound):
    world = await _world(db_session, "-template", wrote_hours_ago=48)
    row = await _due(db_session, world, template=TEMPLATE)

    assert (await svc.send(db_session, row.id))[0] == STATUS_SENT  # type: ignore[arg-type]
    assert outbound == [{"content": "Te escribo por tu turno", "template": TEMPLATE}]


async def test_a_template_no_longer_approved_waits_for_the_window(db_session, outbound):
    world = await _world(db_session, "-gone", wrote_hours_ago=48)
    row = await _due(db_session, world, template={**TEMPLATE, "name": "retirada"})

    status, notification_id = await svc.send(db_session, row.id)  # type: ignore[arg-type]

    assert (status, outbound) == (STATUS_FAILED, [])
    assert notification_id is not None
    await db_session.refresh(row)
    assert row.error == ERROR_WINDOW_CLOSED


async def test_one_the_channel_refuses_fails_and_its_author_hears(db_session, monkeypatch):
    world = await _world(db_session, "-refused")

    async def _refuse(session, *, message, conversation) -> None:
        message.status = MESSAGE_STATUS_FAILED
        session.add(message)
        await session.flush()

    monkeypatch.setattr("app.domains.conversations.service._maybe_send_outbound_whatsapp", _refuse)
    row = await _due(db_session, world)

    status, notification_id = await svc.send(db_session, row.id)  # type: ignore[arg-type]

    assert status == STATUS_FAILED
    assert notification_id is not None
    await db_session.refresh(row)
    assert (row.status, row.error) == (STATUS_FAILED, ERROR_SEND_FAILED)
    # The conversation shows the failed message, and that it was scheduled.
    message = await db_session.get(Message, row.message_id)
    assert message is not None
    assert message.status == MESSAGE_STATUS_FAILED
    assert t("es", "scheduled_messages.activity.send_failed") in await _activities(
        db_session, world
    )


async def test_a_send_that_raises_fails_instead_of_staying_taken(db_session, monkeypatch):
    world = await _world(db_session, "-raises")
    row = await _due(db_session, world)

    async def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("se cortó")

    monkeypatch.setattr(svc, "create_message", _boom)

    status, notification_id = await svc.send(db_session, row.id)  # type: ignore[arg-type]

    assert status == STATUS_FAILED
    assert notification_id is not None
    await db_session.refresh(row)
    assert (row.status, row.error, row.message_id) == (STATUS_FAILED, ERROR_SEND_FAILED, None)


async def test_one_a_stopped_run_left_fails_later_and_is_never_sent_again(db_session, outbound):
    world = await _world(db_session, "-stale")
    stopped = await _due(db_session, world)
    sending = await _due(db_session, world)
    stopped.status = sending.status = STATUS_SENDING
    stopped.updated_at = datetime.now(UTC) - svc.STALE - timedelta(minutes=1)
    db_session.add_all([stopped, sending])
    await db_session.flush()

    # Taken: no run sends them again.
    assert await svc.due_ids(db_session) == []
    assert await svc.send(db_session, stopped.id) == (None, None)  # type: ignore[arg-type]

    assert await svc.stale_ids(db_session) == [stopped.id]
    status, notification_id = await svc.fail_stale(db_session, stopped.id)  # type: ignore[arg-type]

    assert status == STATUS_FAILED
    assert notification_id is not None
    await db_session.refresh(stopped)
    assert (stopped.status, stopped.error) == (STATUS_FAILED, ERROR_SEND_FAILED)
    assert t("es", "scheduled_messages.activity.send_failed") in await _activities(
        db_session, world
    )
    # Failed once; the one a run is still sending is left alone.
    assert await svc.fail_stale(db_session, stopped.id) == (None, None)  # type: ignore[arg-type]
    assert await svc.fail_stale(db_session, sending.id) == (None, None)  # type: ignore[arg-type]
    await db_session.refresh(sending)
    assert sending.status == STATUS_SENDING
    assert outbound == []


async def test_the_worker_task_sends_them_and_announces_the_failed(
    db_session, outbound, monkeypatch
):
    open_world = await _world(db_session, "-task-open")
    closed_world = await _world(db_session, "-task-closed", wrote_hours_ago=30)
    stuck_world = await _world(db_session, "-task-stuck")
    sent_row = await _due(db_session, open_world)
    failed_row = await _due(db_session, closed_world)
    stuck_row = await _due(db_session, stuck_world)
    stuck_row.status = STATUS_SENDING
    stuck_row.updated_at = datetime.now(UTC) - svc.STALE - timedelta(minutes=1)
    db_session.add(stuck_row)
    await db_session.flush()
    announced: list[tuple[str, int]] = []

    async def _mail(notification_id: int) -> None:
        announced.append(("mail", notification_id))

    async def _push(notification_id: int) -> None:
        announced.append(("push", notification_id))

    monkeypatch.setattr("app.domains.notifications.mailer.enqueue_notification_email", _mail)
    monkeypatch.setattr("app.domains.notifications.push.enqueue_notification_push", _push)

    # The worker's task on the test's connection, in a savepoint.
    connection = db_session.bind
    async with connection.begin_nested():
        result = await worker.send_scheduled_messages_task({"engine": connection})

    assert result == {"sent": 1, "failed": 2}
    for row in (sent_row, failed_row, stuck_row):
        await db_session.refresh(row)
    assert (sent_row.status, failed_row.status, stuck_row.status) == (
        STATUS_SENT,
        STATUS_FAILED,
        STATUS_FAILED,
    )

    async def _notification(world: dict[str, Any]) -> int | None:
        return (
            (
                await db_session.exec(
                    select(Notification).where(
                        Notification.notification_type
                        == NOTIFICATION_TYPE_SCHEDULED_MESSAGE_FAILED,
                        Notification.primary_actor_id == world["conv"].id,
                    )
                )
            )
            .one()
            .id
        )

    # Each announced as soon as it failed: the stuck one first.
    stuck, closed = await _notification(stuck_world), await _notification(closed_world)
    assert announced == [("mail", stuck), ("push", stuck), ("mail", closed), ("push", closed)]
    assert outbound == [{"content": "Te escribo por tu turno", "template": None}]


def test_the_worker_sends_them_every_minute():
    WorkerSettings.configure()
    assert "send_scheduled_messages_task" in [
        getattr(f, "__name__", getattr(f, "name", None)) for f in WorkerSettings.functions
    ]
    [cron] = [
        c for c in WorkerSettings.cron_jobs if c.coroutine is worker.send_scheduled_messages_task
    ]
    assert cron.minute == set(range(60))
    assert cron.timeout_s == worker.JOB_TIMEOUT_SECONDS
