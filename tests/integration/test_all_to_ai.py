"""«Pasar todas a la IA»: the open conversations go to the AI of their inbox."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app.core.realtime import get_broadcaster
from app.domains.ai_agent import all_to_ai
from app.domains.contacts.models import Contact
from app.domains.conversations.models import (
    CONVERSATION_STATUS_OPEN,
    CONVERSATION_STATUS_PENDING,
    CONVERSATION_STATUS_SNOOZED,
)
from app.domains.conversations.service import update_assignee
from app.domains.whatsapp import business_agent as ba
from tests.integration.test_ai_agent import (  # noqa: F401
    ContactInboxBuilder,
    _ai_bot,
    _conversation,
    _inbox,
    _incoming,
    _member,
    _seed_user,
    client,
    queued,
)
from tests.integration.test_whatsapp_business_agent import (
    _THREAD_CONTROL,
    _activities,
    _headers,
    _only_conversation,
    _seed,
    _team_conversation,
)

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def _our_app(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(ba, "get_settings", lambda: SimpleNamespace(meta_app_id="111"))
    monkeypatch.setattr(ba, "_THREAD_CONTROL_RETRY_SECONDS", ())


@pytest.fixture
def runs(monkeypatch) -> list[dict[str, int]]:
    found: list[dict[str, int]] = []

    async def fake(**kwargs: int) -> None:
        found.append(kwargs)

    monkeypatch.setattr("app.workers.all_to_ai.enqueue_all_to_ai", fake)
    return found


async def _forget(account_id: int) -> None:
    await (await get_broadcaster()).redis.delete(all_to_ai._key(account_id))


@respx.mock
async def test_meta_takes_the_team_conversations(db_session):
    _, inbox, conversation = await _team_conversation(db_session)
    account_id = conversation.account_id
    await _forget(account_id)
    from sqlmodel import select

    from app.domains.users.models import AccountUser

    user_id = (
        await db_session.exec(select(AccountUser.user_id).where(AccountUser.account_id == account_id))
    ).one()
    await update_assignee(db_session, conversation=conversation, assignee_id=user_id)
    route = respx.post(_THREAD_CONTROL).mock(return_value=httpx.Response(200, json={}))

    assert (await all_to_ai.status(db_session, account_id))["pending"] == 1
    state = await all_to_ai.run(db_session, account_id=account_id, user_id=user_id)

    assert state == {"running": False, "total": 1, "done": 1, "failed": 0}
    assert json.loads(route.calls.last.request.content)["action"] == "release"
    conversation = await _only_conversation(db_session, inbox)
    assert ba.thread_owner(conversation) == ba.OWNER_AI_AGENT
    assert conversation.assignee_id is None
    assert conversation.status == CONVERSATION_STATUS_OPEN
    assert any("Agente Uno" in line for line in await _activities(db_session, conversation))
    after = await all_to_ai.status(db_session, account_id)
    assert after["available"] and after["pending"] == 0 and after["run"] == state

    # Meta had it already and only a name was left: no need to ask Meta.
    calls = route.call_count
    await update_assignee(db_session, conversation=conversation, assignee_id=user_id)
    state = await all_to_ai.run(db_session, account_id=account_id, user_id=user_id)
    assert state["done"] == 1 and route.call_count == calls
    assert (await _only_conversation(db_session, inbox)).assignee_id is None


@respx.mock
async def test_a_refusal_leaves_it_with_the_team(db_session):
    _, inbox, conversation = await _team_conversation(db_session)
    account_id, inbox_id = conversation.account_id, inbox.id
    respx.post(_THREAD_CONTROL).mock(
        return_value=httpx.Response(400, json={"error": {"message": "no"}})
    )
    from sqlmodel import select

    from app.domains.conversations.models import Conversation
    from app.domains.users.models import AccountUser

    user_id = (
        await db_session.exec(select(AccountUser.user_id).where(AccountUser.account_id == account_id))
    ).one()
    # What the test saved must survive the rollback of the failed one.
    await db_session.commit()
    state = await all_to_ai.run(db_session, account_id=account_id, user_id=user_id)
    assert state == {"running": False, "total": 1, "done": 0, "failed": 1}
    row = (
        await db_session.exec(select(Conversation).where(Conversation.inbox_id == inbox_id))
    ).one()
    assert ba.thread_owner(row) == ba.OWNER_APP


async def test_snoozed_and_blocked_stay(db_session):
    _, _, conversation = await _team_conversation(db_session)
    account_id = conversation.account_id
    conversation.status = CONVERSATION_STATUS_SNOOZED
    db_session.add(conversation)
    await db_session.flush()
    assert (await all_to_ai.status(db_session, account_id))["pending"] == 0
    conversation.status = CONVERSATION_STATUS_OPEN
    contact = await db_session.get(Contact, conversation.contact_id)
    contact.blocked = True
    db_session.add_all([conversation, contact])
    await db_session.flush()
    assert (await all_to_ai.status(db_session, account_id))["pending"] == 0


async def test_our_ai_takes_them_and_answers_only_what_is_recent(db_session, queued):  # noqa: F811
    owner, _ = await _seed_user(db_session, "all")
    inbox = await _inbox(db_session, owner)
    member, _ = await _member(db_session, owner, inbox, "all-m")
    other = await _inbox(db_session, owner)
    recent = await _conversation(db_session, owner, inbox)
    old = await _conversation(db_session, owner, inbox)
    untouched = await _conversation(db_session, owner, other)
    for conv in (recent, old):
        await update_assignee(db_session, conversation=conv, assignee_id=member.id)
    last = await _incoming(db_session, recent, "¿Siguen abiertos?")
    stale = await _incoming(db_session, old, "Hola")
    stale.created_at = datetime.now(UTC) - timedelta(days=5)
    db_session.add(stale)
    await db_session.flush()
    bot = await _ai_bot(db_session, owner, inbox)

    state = await all_to_ai.run(db_session, account_id=owner.account.id, user_id=owner.user.id)

    assert state["done"] == 2 and state["failed"] == 0
    for conv in (recent, old):
        await db_session.refresh(conv)
        assert conv.status == CONVERSATION_STATUS_PENDING
        assert conv.assignee_agent_bot_id == bot.id and conv.assignee_id is None
    assert queued == [(recent.id, last.id)]
    await db_session.refresh(untouched)
    assert untouched.status == CONVERSATION_STATUS_OPEN


async def test_the_button_is_for_administrators_and_runs_once(client, db_session, runs):  # noqa: F811
    owner, _, inbox = await _seed(db_session)
    account_id = owner.account.id
    await _forget(account_id)
    headers = await _headers(db_session, owner.user)
    url = f"/api/v1/accounts/{account_id}/all_to_ai"
    empty = (await client.post(url, headers=headers)).json()
    assert empty == {"available": True, "pending": 0, "run": None} and runs == []


    from app.domains.conversations.service import ConversationBuilderParams, create_conversation

    contact = Contact(account_id=account_id, name="Ana", phone_number="+59899123456")
    db_session.add(contact)
    await db_session.flush()
    ci = await ContactInboxBuilder(
        session=db_session, contact=contact, inbox=inbox, source_id="59899123456"
    ).perform()
    await create_conversation(db_session, contact_inbox=ci, params=ConversationBuilderParams())

    headers = await _headers(db_session, owner.user)
    body = (await client.post(url, headers=headers)).json()
    assert body["run"] == {"running": True, "total": 1, "done": 0, "failed": 0}
    headers = await _headers(db_session, owner.user)
    await client.post(url, headers=headers)
    assert runs == [{"account_id": account_id, "user_id": owner.user.id}]

    _, agent_headers = await _member(db_session, owner, inbox, "all-agent")
    assert (await client.get(url, headers=agent_headers)).status_code in (401, 403)
    await _forget(account_id)


async def test_without_an_ai_there_is_no_button(db_session):
    owner, _, _ = await _seed(db_session, business_agent=False)
    await _forget(owner.account.id)
    assert await all_to_ai.status(db_session, owner.account.id) == {
        "available": False,
        "pending": 0,
        "run": None,
    }
