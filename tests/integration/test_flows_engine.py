"""F25 — a flow from the customer's message to its last block, on WhatsApp and
Instagram: what starts it, how it goes on, what ends it. Graph mocked."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from itertools import count
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import update
from sqlmodel import col, select

from app.core.config import get_settings
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.agent_bots.models import AGENT_BOT_TYPE_AI, AgentBot, AgentBotInbox
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactMergeAction
from app.domains.conversations.models import (
    CONVERSATION_STATUS_OPEN,
    CONVERSATION_STATUS_PENDING,
    MESSAGE_TYPE_ACTIVITY,
    MESSAGE_TYPE_INCOMING,
    MESSAGE_TYPE_OUTGOING,
    Conversation,
    Message,
)
from app.domains.conversations.service import (
    MessageBuilderParams,
    create_message,
    wait_for_pending_sends,
)
from app.domains.crm.models import CrmOpportunity
from app.domains.flows import engine
from app.domains.flows import graph as g
from app.domains.flows.models import (
    ACTIVE,
    ENDED,
    FAILED,
    FINISHED,
    OPT_OUT,
    OTHER,
    PAUSED,
    PERSON,
    REPLACED,
    RUNNING,
    SLEEPING,
    STEPS,
    WAITING,
    WINDOW,
    Flow,
    FlowRun,
    FlowStep,
    FlowVersion,
)
from app.domains.inboxes.models import WHATSAPP_PROVIDER_CLOUD
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.instagram.incoming import process_instagram_webhook
from app.domains.lifecycle.service import contact_stage, save_settings, stages_of
from app.domains.teams.models import Team
from app.domains.whatsapp.incoming_cloud import process_cloud_webhook
from app.domains.working_hours.models import WorkingHour
from app.workers.flows import run_due_flows_task, run_flow_task

pytestmark = pytest.mark.integration

PHONE = "59899111222"
_ids = count(1)


# ---------------------------------------------------------------------------
# A business, its customer and what they get
# ---------------------------------------------------------------------------
class Shop:
    """One inbox with its flows; ``sent`` is what Meta got from it."""

    def __init__(self, session: Any, owner: Any, inbox: Any, channel: Any, network: str) -> None:
        self.session, self.owner, self.network = session, owner, network
        self.inbox, self.channel = inbox, channel
        self.account_id, self.inbox_id = owner.account.id, inbox.id
        self.sent: list[dict[str, Any]] = []
        self.refuse = False
        # Who wrote each comment: Instagram says it when it takes the answer.
        self.authors: dict[str, str] = {}

    # -- its flows --
    async def flow(
        self,
        nodes: dict[str, tuple[str, dict[str, Any]]],
        edges: list[tuple[str, str]],
        *,
        on: str = g.ON_KEYWORD,
        words: tuple[str, ...] = ("precio",),
        notice: bool = False,
        **more: Any,
    ) -> Flow:
        """``edges`` as ``("start", "hello")`` or ``("hello.yes", "bye")``;
        ``more`` is the start's."""
        start = {"on": on, "words": list(words), **more}
        graph = g.clean(
            {
                "nodes": [
                    {"id": "start", "kind": g.START, "data": start},
                    *({"id": i, "kind": kind, "data": data} for i, (kind, data) in nodes.items()),
                ],
                "edges": [
                    {
                        "from": source.split(".")[0],
                        "port": (source + ".next").split(".")[1],
                        "to": to,
                    }
                    for source, to in edges
                ],
                "notice": notice,
            }
        )
        assert g.problems(graph, self.network) == []
        flow = Flow(
            account_id=self.account_id,
            inbox_id=self.inbox_id,
            name="Precios",
            status=ACTIVE,
            draft=graph,
            version=1,
        )
        self.session.add(flow)
        await self.session.flush()
        self.session.add(
            FlowVersion(account_id=self.account_id, flow_id=flow.id, number=1, graph=graph)
        )
        await self.session.flush()
        return flow

    # -- the customer --
    async def says(self, text: str, *, sender: str = PHONE) -> Message:
        return await self._comes({"text": text}, sender)

    async def taps(self, title: str, *, of: int = -1, sender: str = PHONE) -> Message:
        """The button of the last message they got, or of the ``of``-th."""
        for button_id, button_title in self.buttons(of):
            if button_title == title:
                return await self._comes({"text": title, "payload": button_id}, sender)
        raise AssertionError(f"no {title} in {self.buttons(of)}")

    async def _comes(self, what: dict[str, str], sender: str) -> Message:
        mid = f"in.{next(_ids)}"
        if self.network == g.WHATSAPP:
            kind = (
                {"type": "text", "text": {"body": what["text"]}}
                if "payload" not in what
                else {
                    "type": "interactive",
                    "interactive": {
                        "type": "button_reply",
                        "button_reply": {"id": what["payload"], "title": what["text"]},
                    },
                }
            )
            value = {
                "messaging_product": "whatsapp",
                "metadata": {"phone_number_id": "PNFLOW"},
                "contacts": [{"profile": {"name": "Ana"}, "wa_id": sender}],
                "messages": [{"from": sender, "id": mid, "timestamp": "1763050000", **kind}],
            }
            await process_cloud_webhook(
                self.session,
                channel=self.channel,
                inbox=self.inbox,
                payload={
                    "object": "whatsapp_business_account",
                    "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": value}]}],
                },
            )
        else:
            event = (
                {"message": {"mid": mid, "text": what["text"]}}
                if "payload" not in what
                else {"postback": {"mid": mid, "title": what["text"], "payload": what["payload"]}}
            )
            await self.instagram_event(sender, self.channel.instagram_id, event)
        await self.session.commit()
        await wait_for_pending_sends(self.session)
        return (await self.session.exec(select(Message).where(Message.source_id == mid))).one()

    async def instagram_event(self, sender: str, recipient: str, event: dict[str, Any]) -> None:
        messaging = {
            "sender": {"id": sender},
            "recipient": {"id": recipient},
            "timestamp": 1700000001,
            **event,
        }
        entry = {"id": self.channel.instagram_id, "time": 1700000000, "messaging": [messaging]}
        await process_instagram_webhook(
            self.session, payload={"object": "instagram", "entry": [entry]}
        )

    # -- what Meta gets --
    def answers(self, request: httpx.Request) -> httpx.Response:
        if self.refuse:
            return httpx.Response(400, json={"error": {"message": "No se puede", "code": 131047}})
        body = json.loads(request.content)
        self.sent.append(body)
        mid = f"out.{next(_ids)}"
        answer = {"messages": [{"id": mid}], "message_id": mid}
        if self.network == g.INSTAGRAM and "comment_id" in body["recipient"]:
            answer["recipient_id"] = self.authors[body["recipient"]["comment_id"]]
        return httpx.Response(200, json=answer)

    def texts(self) -> list[str]:
        out = []
        for body in self.sent:
            if self.network == g.WHATSAPP:
                kind = body[body["type"]]
                out.append(kind.get("body", kind.get("caption")))
                if isinstance(out[-1], dict):
                    out[-1] = out[-1]["text"]
            else:
                message = body["message"]
                payload = message.get("attachment", {}).get("payload", {})
                out.append(message.get("text") or payload.get("text"))
        return out

    def buttons(self, of: int = -1) -> list[tuple[str, str]]:
        body = self.sent[of]
        if self.network == g.WHATSAPP:
            action = body["interactive"]["action"]
            replies = [b["reply"] for b in action.get("buttons", [])]
            replies += [r for s in action.get("sections", []) for r in s["rows"]]
            return [(r["id"], r["title"]) for r in replies]
        payload = body["message"]["attachment"]["payload"]
        return [(b["payload"], b["title"]) for b in payload["buttons"] if b["type"] == "postback"]

    # -- the panel --
    async def runs(self) -> list[FlowRun]:
        rows = await self.session.exec(
            select(FlowRun)
            .where(FlowRun.account_id == self.account_id)
            .order_by(col(FlowRun.id))
            .execution_options(populate_existing=True)
        )
        return list(rows.all())

    async def run(self) -> tuple[str, str | None]:
        """The last run: how it is and, if it ended, why."""
        last = (await self.runs())[-1]
        return last.status, last.reason

    async def conversation(self) -> Conversation:
        return (
            await self.session.exec(
                select(Conversation)
                .where(Conversation.account_id == self.account_id)
                .order_by(col(Conversation.id).desc())
                .limit(1)
                .execution_options(populate_existing=True)
            )
        ).one()

    async def person_says(self, text: str, **more: Any) -> Message:
        message = await create_message(
            self.session,
            conversation=await self.conversation(),
            params=MessageBuilderParams(content=text, message_type="outgoing", **more),
            user_id=self.owner.user.id,
        )
        await self.session.commit()
        return message

    async def lines(self) -> list[str]:
        """The activity lines."""
        rows = await self.session.exec(
            select(Message.content).where(
                Message.account_id == self.account_id, Message.message_type == MESSAGE_TYPE_ACTIVITY
            )
        )
        return [str(row) for row in rows.all()]


async def _shop(session: Any, suffix: str, network: str = g.WHATSAPP) -> Shop:
    owner = await AccountBuilder(
        session,
        AccountBuilderParams(
            email=f"admin{suffix}@flows.example.com",
            account_name=f"FLOWS{suffix}",
            user_full_name="Admin",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    params: dict[str, Any] = {"instagram_id": f"IG{suffix}", "access_token": "tok"}
    if network == g.WHATSAPP:
        params = {
            "phone_number": f"+5987{abs(hash(suffix)) % 10**7:07d}",
            "provider": WHATSAPP_PROVIDER_CLOUD,
            "provider_config": {
                "api_key": "tok",
                "phone_number_id": "PNFLOW",
                "business_account_id": "WABA",
            },
        }
    built = await InboxBuilder(
        session,
        InboxBuilderParams(
            account=owner.account, name="Canal", channel_type=network, channel_params=params
        ),
    ).perform()
    await session.commit()
    return Shop(session, owner, built.inbox, built.channel, network)


@pytest.fixture
def work(delivered: Any, monkeypatch: Any) -> Callable[[], Awaitable[int]]:
    """``await work()``: the minute's tick of the worker. Nothing is queued
    on its own, so a test sees each step, and one goes after the other: they
    share the test's connection."""
    monkeypatch.setattr("app.workers.flows.enqueue_after_commit", lambda _session, _run_id: None)
    monkeypatch.setattr("app.workers.due.AT_ONCE", 1)

    async def tick() -> int:
        await delivered()
        return await run_due_flows_task({})

    return tick


@pytest.fixture
def ai(monkeypatch: Any) -> list[int]:
    """The messages the AI was asked to answer."""
    asked: list[int] = []
    monkeypatch.setattr(
        "app.workers.ai_agent.enqueue_after_commit",
        lambda _session, *, conversation_id, message_id: asked.append(message_id),
    )
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test")
    return asked


@pytest.fixture
def meta() -> Any:
    with respx.mock(assert_all_called=False) as mock:
        yield mock


@pytest.fixture
async def shop(db_session: Any, meta: Any) -> Shop:
    made = await _shop(db_session, "-wa")
    meta.post(url__regex=r"https://graph\.facebook\.com/[^/]+/PNFLOW/messages").mock(
        side_effect=made.answers
    )
    return made


@pytest.fixture
async def insta(db_session: Any, meta: Any) -> Shop:
    made = await _shop(db_session, "-ig", g.INSTAGRAM)
    meta.post(url__regex=r"https://graph\.\w+\.com/[^/]+/(me|IG-ig)/messages").mock(
        side_effect=made.answers
    )
    return made


async def _ai_bot(shop: Shop, mode: str = "live") -> AgentBot:
    bot = AgentBot(
        account_id=shop.account_id,
        name="Sofi",
        bot_type=AGENT_BOT_TYPE_AI,
        bot_config={"instructions": "Vendemos cursos.", "mode": mode},
    )
    shop.session.add(bot)
    await shop.session.flush()
    shop.session.add(
        AgentBotInbox(account_id=shop.account_id, inbox_id=shop.inbox_id, agent_bot_id=bot.id)
    )
    await shop.session.flush()
    return bot


def _text(text: str, **more: Any) -> tuple[str, dict[str, Any]]:
    return g.MESSAGE, {"text": text, **more}


def _asks(text: str, *titles: str) -> tuple[str, dict[str, Any]]:
    """Its buttons are a, b, c…"""
    return _text(text, buttons=[{"id": "abc"[i], "title": t} for i, t in enumerate(titles)])


async def _menu(shop: Shop, **more: Any) -> Flow:
    """«precio» → a menu of two → an answer to each."""
    return await shop.flow(
        {
            "menu": _asks("¿Qué curso?", "Excel", "Inglés"),
            "excel": _text("Excel sale 100"),
            "ingles": _text("Inglés sale 200"),
        },
        [("start", "menu"), ("menu.a", "excel"), ("menu.b", "ingles")],
        **more,
    )


async def _later(shop: Shop, hours: float) -> None:
    """Everything so far happened ``hours`` earlier."""
    back = timedelta(hours=hours)
    for model in (Message, FlowRun, FlowStep):
        rows = await shop.session.exec(select(model).where(model.account_id == shop.account_id))
        for row in rows.all():
            row.created_at -= back
            if getattr(row, "resume_at", None) is not None:
                row.resume_at -= back
            if isinstance(row, FlowRun):
                row.pending = [
                    {**each, "at": (datetime.fromisoformat(each["at"]) - back).isoformat()}
                    for each in row.pending
                ]
            shop.session.add(row)
    await shop.session.commit()


# ---------------------------------------------------------------------------
# From start to end
# ---------------------------------------------------------------------------
async def test_a_word_starts_it_and_a_tap_goes_on(shop, work, ai):
    flow = await _menu(shop, notice=True)
    await _ai_bot(shop)

    await shop.says("Hola, ¿qué PRECIOS tienen?")
    assert await shop.run() == (RUNNING, None)
    await work()

    assert shop.texts() == ["¿Qué curso?\n\nRespuesta automática."]
    step = (
        await shop.session.exec(select(FlowStep).where(FlowStep.account_id == shop.account_id))
    ).one()
    assert shop.buttons() == [(f"flow:{step.id}:a", "Excel"), (f"flow:{step.id}:b", "Inglés")]
    assert await shop.run() == (WAITING, None)
    said = await shop.session.get(Message, step.message_id)
    assert said.content_attributes["flow"] == {"id": flow.id, "name": "Precios"}
    assert said.source_id

    tap = await shop.taps("Inglés")
    assert tap.content == "Inglés"
    await work()

    # The notice goes only in the first one.
    assert shop.texts()[1:] == ["Inglés sale 200"]
    assert await shop.run() == (ENDED, FINISHED)
    assert ai == []
    # Nothing left to do.
    assert await work() == 0


async def test_writing_the_title_is_like_tapping_it(shop, work):
    await _menu(shop)
    await shop.says("precio")
    await work()
    await shop.says("excel!")
    await work()
    assert shop.texts()[-1] == "Excel sale 100"


async def test_something_else_ends_it_and_the_ai_answers(shop, work, ai):
    await _menu(shop)
    await _ai_bot(shop)
    await shop.says("precio")
    await work()

    message = await shop.says("¿Dónde quedan?")

    assert await shop.run() == (ENDED, OTHER)
    assert ai == [message.id]


async def test_a_button_that_leads_nowhere_is_the_ais(shop, work, ai):
    await shop.flow({"menu": _asks("¿Qué curso?", "Excel")}, [("start", "menu")])
    await _ai_bot(shop)
    await shop.says("precio")
    await work()
    tap = await shop.taps("Excel")
    assert ai == []
    await work()
    assert await shop.run() == (ENDED, FINISHED)
    assert ai == [tap.id]


async def test_the_menu_works_again_and_a_double_tap_counts_once(shop, work):
    await _menu(shop)
    await shop.says("precio")
    await work()
    await shop.taps("Excel")
    await shop.taps("Excel", of=0)
    await work()
    assert shop.texts()[1:] == ["Excel sale 100"]
    # Another button of the same message, and later the first one again.
    await shop.taps("Inglés", of=0)
    await work()
    await _later(shop, 1)
    await shop.taps("Excel", of=0)
    await work()
    assert shop.texts()[1:] == ["Excel sale 100", "Inglés sale 200", "Excel sale 100"]
    assert len(await shop.runs()) == 1


async def test_every_button_gets_its_answer_however_fast(shop, work, ai):
    await _ai_bot(shop)
    await shop.flow(
        {
            "menu": _asks("¿Qué curso?", "Excel", "Inglés", "Otro"),
            "excel": _text("Excel sale 100"),
            "more": _text("Empieza en marzo"),
            "ingles": _asks("¿De qué nivel?", "Básico", "Avanzado"),
        },
        [("start", "menu"), ("menu.a", "excel"), ("excel", "more"), ("menu.b", "ingles")],
    )
    await shop.says("precio")
    await work()
    # The worker gets to them when they tapped the three.
    await shop.taps("Inglés", of=0)
    await shop.taps("Excel", of=0)
    other = await shop.taps("Otro", of=0)
    await work()
    assert shop.texts()[1:] == ["¿De qué nivel?", "Excel sale 100", "Empieza en marzo"]
    # The one that leads nowhere is the AI's, and it was the last.
    assert ai == [other.id]
    assert [(r.status, r.reason) for r in await shop.runs()] == [(ENDED, FINISHED)]


async def test_a_tap_while_it_answers_another_waits_its_turn(shop, work, monkeypatch):
    """The worker has the run, half way through a path of two messages."""
    await shop.flow(
        {
            "menu": _asks("¿Qué curso?", "Excel", "Inglés"),
            "excel": _text("Excel sale 100"),
            "more": _text("Empieza en marzo"),
            "ingles": _text("Inglés sale 200"),
        },
        [("start", "menu"), ("menu.a", "excel"), ("excel", "more"), ("menu.b", "ingles")],
    )
    await shop.says("precio")
    await work()
    from app.domains.conversations import service as conversations

    real = conversations.finish_sends
    due: list[int] = []

    async def and_then_a_tap(session: Any) -> list[str]:
        failed = await real(session)
        monkeypatch.setattr(conversations, "finish_sends", real)
        await shop.taps("Inglés", of=0)
        await shop.session.commit()
        # No other worker takes it: it would get ahead of this one.
        due.extend(await engine.due(session, 10))
        return failed

    await shop.taps("Excel", of=0)
    monkeypatch.setattr(conversations, "finish_sends", and_then_a_tap)
    await work()
    assert shop.texts()[1:] == ["Excel sale 100", "Empieza en marzo", "Inglés sale 200"]
    assert due == []
    assert await shop.run() == (ENDED, FINISHED)


async def test_a_person_takes_it_while_a_message_goes_out(shop, work, ai, monkeypatch):
    """What was left for the AI is theirs by then."""
    await _ai_bot(shop)
    await shop.flow(
        {"menu": _asks("¿Qué curso?", "Excel", "Otro"), "excel": _text("Excel sale 100")},
        [("start", "menu"), ("menu.a", "excel")],
    )
    await shop.says("precio")
    await work()
    from app.domains.conversations import service as conversations

    real = conversations.finish_sends
    kept: list[Any] = []

    async def and_a_person_takes_it(session: Any) -> list[str]:
        failed = await real(session)
        kept.extend(session.identity_map.values())  # Python may not have let go of it yet.
        await shop.session.exec(
            update(Conversation).values(
                assignee_id=shop.owner.user.id,
                assignee_agent_bot_id=None,
                status=CONVERSATION_STATUS_OPEN,
            )
        )
        await shop.session.commit()
        return failed

    await shop.taps("Excel", of=0)
    await shop.taps("Otro", of=0)
    monkeypatch.setattr(conversations, "finish_sends", and_a_person_takes_it)
    await work()
    assert shop.texts()[1:] == ["Excel sale 100"]
    assert ai == []
    assert await shop.run() == (ENDED, FINISHED)


async def test_another_word_changes_flows(shop, work):
    await _menu(shop)
    await shop.flow({"hi": _text("Abrimos de 9 a 18")}, [("start", "hi")], words=("horario",))
    await shop.says("precio")
    await work()
    await shop.says("mejor decime el horario")
    await work()
    assert shop.texts()[-1] == "Abrimos de 9 a 18"
    assert [(r.status, r.reason) for r in await shop.runs()] == [(ENDED, OTHER), (ENDED, FINISHED)]


async def test_another_word_takes_the_place_of_a_sleeping_one(shop, work):
    await shop.flow(
        {"rest": (g.WAIT, {"minutes": 60}), "more": _text("¿Seguís ahí?")},
        [("start", "rest"), ("rest", "more")],
    )
    await shop.flow({"hi": _text("Abrimos de 9 a 18")}, [("start", "hi")], words=("horario",))
    await shop.says("precio")
    await work()
    await shop.says("horario")
    await work()
    assert shop.texts() == ["Abrimos de 9 a 18"]
    assert [r.reason for r in await shop.runs()] == [REPLACED, FINISHED]


# ---------------------------------------------------------------------------
# The team
# ---------------------------------------------------------------------------
async def test_a_person_writing_ends_it(shop, work, ai):
    await _menu(shop)
    await _ai_bot(shop)
    await shop.says("precio")
    await work()

    await shop.person_says("Hola, soy Marta. ¿En qué te ayudo?")
    assert await shop.run() == (ENDED, PERSON)

    # Its buttons are still on the customer's phone: Marta answers those.
    await shop.taps("Excel", of=0)
    await work()
    assert len(shop.sent) == 2
    # And for a day no flow gets in the way.
    await shop.says("precio")
    assert len(await shop.runs()) == 1
    await _later(shop, 25)
    await shop.says("precio")
    assert await shop.run() == (RUNNING, None)


async def test_what_isnt_a_person_doesnt_end_it(shop, work):
    await _menu(shop)
    await shop.says("precio")
    await work()
    await shop.person_says("Una nota", private=True)
    await shop.person_says("Recordatorio", content_attributes={"scheduled_message_id": 1})
    await shop.person_says("Oferta", campaign_id=1)
    assert await shop.run() == (WAITING, None)
    await shop.taps("Excel", of=0)
    await work()
    assert shop.texts()[-1] == "Excel sale 100"


async def test_a_person_writing_while_it_runs_stops_the_rest(shop, work, monkeypatch):
    """The worker has the run when somebody answers."""
    await shop.flow({"one": _text("Uno"), "two": _text("Dos")}, [("start", "one"), ("one", "two")])
    from app.domains.conversations import service as conversations

    await shop.says("precio")
    conversation_id = (await shop.conversation()).id
    real = conversations.finish_sends

    async def and_then_marta(session: Any) -> list[str]:
        failed = await real(session)
        monkeypatch.setattr(conversations, "finish_sends", real)
        await create_message(
            session,
            conversation=await session.get(Conversation, conversation_id),
            params=MessageBuilderParams(content="Soy Marta", message_type="outgoing"),
            user_id=shop.owner.user.id,
        )
        return failed

    monkeypatch.setattr(conversations, "finish_sends", and_then_marta)
    await work()
    assert shop.texts() == ["Uno", "Soy Marta"]
    assert await shop.run() == (ENDED, PERSON)


async def test_opting_out_ends_it(shop, work):
    await _menu(shop)
    await shop.says("precio")
    await work()
    await shop.says("BAJA")
    assert await shop.run() == (ENDED, OPT_OUT)


async def test_nobody_elses_conversation(shop, work, ai):
    await _menu(shop)
    await shop.says("hola")
    conversation = await shop.conversation()
    contact = await shop.session.get(Contact, conversation.contact_id)

    contact.blocked = True
    await shop.session.flush()
    await shop.says("precio")
    contact.blocked = False
    conversation.ai_mode = True
    await shop.session.flush()
    await shop.says("precio")
    assert await shop.runs() == []

    conversation.ai_mode = False
    await shop.session.flush()
    await shop.says("precio")
    assert await shop.run() == (RUNNING, None)
    # Blocked before the worker got to it.
    contact.blocked = True
    await shop.session.flush()
    await work()
    assert shop.sent == []
    assert await shop.run() == (ENDED, OTHER)


# ---------------------------------------------------------------------------
# What starts it
# ---------------------------------------------------------------------------
async def test_the_first_message_and_any_other(shop, work):
    await shop.flow({"hi": _text("Bienvenida")}, [("start", "hi")], on=g.ON_FIRST_MESSAGE)
    await shop.flow({"hi": _text("Ya te leemos")}, [("start", "hi")], on=g.ON_ANY_MESSAGE)
    await _menu(shop)

    await shop.says("hola")
    await work()
    await shop.says("¿están?")
    await work()
    # Once a day each person, or it would answer every message.
    await shop.says("¿hola?")
    await work()
    assert shop.texts() == ["Bienvenida", "Ya te leemos"]
    # The words go first.
    await shop.says("precio")
    await work()
    assert shop.texts()[-1] == "¿Qué curso?"
    await _later(shop, 25)
    await shop.says("otra vez yo")
    await work()
    assert shop.texts()[-1] == "Ya te leemos"
    # Somebody else.
    await shop.says("buenas", sender="59899333444")
    await work()
    assert shop.texts()[-1] == "Bienvenida"


async def test_two_machines_answering_each_other_stop(shop, work):
    await shop.flow({"hi": _text("Nuestro precio es 100")}, [("start", "hi")])
    for _ in range(8):
        await shop.says("Gracias por escribir. Nuestro precio es 90")
        await work()
    assert len(shop.sent) == 5


async def test_an_answer_to_something_else_starts_nothing(shop, work):
    await _menu(shop)
    await shop.says("hola")
    message = await create_message(
        shop.session,
        conversation=await shop.conversation(),
        params=MessageBuilderParams(
            content="precio", message_type="incoming", content_attributes={"poll_answer": {}}
        ),
        user_id=None,
    )
    assert message.message_type == MESSAGE_TYPE_INCOMING
    assert await shop.runs() == []


async def test_only_an_active_flow_starts_or_goes_on(shop, work):
    flow = await _menu(shop)
    await shop.says("precio")
    await work()
    flow.status = PAUSED
    await shop.session.flush()
    await shop.taps("Excel")
    await shop.says("precio")
    await work()
    assert len(shop.sent) == 1


# ---------------------------------------------------------------------------
# Waiting
# ---------------------------------------------------------------------------
async def test_a_wait_goes_on_when_its_time_comes(shop, work):
    await shop.flow(
        {
            "hi": _text("Te cuento en un rato"),
            "rest": (g.WAIT, {"minutes": 60}),
            "more": _text("¿Seguís ahí?"),
        },
        [("start", "hi"), ("hi", "rest"), ("rest", "more")],
    )
    await shop.says("precio")
    await work()
    assert await shop.run() == (SLEEPING, None)
    assert await work() == 0
    # What they write meanwhile is for the AI or the team.
    await shop.says("dale")
    assert await shop.run() == (SLEEPING, None)
    await _later(shop, 1.1)
    await work()
    assert shop.texts() == ["Te cuento en un rato", "¿Seguís ahí?"]
    assert await shop.run() == (ENDED, FINISHED)


async def test_a_wait_that_ends_if_they_write(shop, work):
    await shop.flow(
        {"rest": (g.WAIT, {"minutes": 60, "stop_if_writes": True}), "more": _text("¿Seguís ahí?")},
        [("start", "rest"), ("rest", "more")],
    )
    await shop.says("precio")
    await work()
    await shop.says("Ya compré, gracias")
    assert await shop.run() == (ENDED, OTHER)


async def _follow_up(shop: Shop, work: Any, **wait: Any) -> None:
    """A menu: a link they are asked about an hour later, and the hours."""
    await shop.flow(
        {
            "menu": _asks("¿Qué necesitás?", "Precios", "Horarios"),
            "link": _text("x.uy/precios"),
            "rest": (g.WAIT, {"minutes": 60, **wait}),
            "seen": _text("¿Pudiste verlo?"),
            "hours": _asks("¿De qué local?", "Centro", "Cordón"),
            "centro": _text("De 9 a 18"),
        },
        [
            ("start", "menu"),
            ("menu.a", "link"),
            ("link", "rest"),
            ("rest", "seen"),
            ("menu.b", "hours"),
            ("hours.a", "centro"),
        ],
    )
    await shop.says("precio")
    await work()
    await shop.taps("Precios", of=0)
    await work()
    assert await shop.run() == (SLEEPING, None)


async def test_a_wait_goes_on_whatever_they_tap(shop, work):
    await _follow_up(shop, work)
    await shop.taps("Horarios", of=0)
    await work()
    # It asks something, and the time of the other keeps running.
    assert await shop.run() == (WAITING, None)
    await shop.says("centro")
    await work()
    assert await shop.run() == (SLEEPING, None)
    await _later(shop, 1.1)
    await work()
    assert shop.texts()[2:] == ["¿De qué local?", "De 9 a 18", "¿Pudiste verlo?"]
    assert await shop.run() == (ENDED, FINISHED)


async def test_a_wait_goes_on_whatever_they_write(shop, work, ai):
    await _ai_bot(shop)
    await _follow_up(shop, work)
    await shop.taps("Horarios", of=0)
    await work()

    message = await shop.says("¿Tienen estacionamiento?")

    # The AI answers it, and whatever comes next: the question is over.
    assert await shop.run() == (SLEEPING, None)
    late = await shop.says("centro")
    assert ai == [message.id, late.id]
    await _later(shop, 1.1)
    await work()
    assert shop.texts()[2:] == ["¿De qué local?", "¿Pudiste verlo?"]


async def test_after_a_wait_they_answer_its_message(shop, work, ai):
    """What they write answers the last message, not the question before it.
    The buttons of that one still work."""
    await _ai_bot(shop)
    await _follow_up(shop, work)
    await shop.taps("Horarios", of=0)
    await work()
    await _later(shop, 1.1)
    await work()
    message = await shop.says("centro")
    assert ai == [message.id]
    await shop.taps("Centro", of=2)
    await work()
    assert shop.texts()[2:] == ["¿De qué local?", "¿Pudiste verlo?", "De 9 a 18"]


async def test_a_tap_too_ends_a_wait_that_ends_if_they_write(shop, work):
    await _follow_up(shop, work, stop_if_writes=True)
    await shop.taps("Horarios", of=0)
    await work()
    await _later(shop, 1.1)
    assert await work() == 0
    assert shop.texts()[2:] == ["¿De qué local?"]
    assert await shop.run() == (WAITING, None)


async def test_the_same_wait_again_starts_over(shop, work):
    await _follow_up(shop, work)
    await _later(shop, 0.5)
    await shop.taps("Precios", of=0)
    await work()
    await _later(shop, 0.6)
    assert await work() == 0
    await _later(shop, 0.5)
    await work()
    assert shop.texts()[1:] == ["x.uy/precios", "x.uy/precios", "¿Pudiste verlo?"]


async def test_what_an_ended_one_had_left_doesnt_come_back(shop, work):
    await _follow_up(shop, work)
    await shop.flow({"hi": _text("¡Hola!")}, [("start", "hi")], words=("hola",))
    await shop.says("hola")
    await work()
    assert [r.reason for r in await shop.runs()] == [REPLACED, FINISHED]
    await shop.taps("Horarios", of=0)
    await work()
    await _later(shop, 1.1)
    assert await work() == 0
    assert shop.texts()[2:] == ["¡Hola!", "¿De qué local?"]


async def test_a_wait_for_nothing_doesnt_wait(shop, work, ai):
    await _ai_bot(shop)
    await shop.flow({"rest": (g.WAIT, {"minutes": 60})}, [("start", "rest")])
    message = await shop.says("precio")
    await work()
    assert await shop.run() == (ENDED, FINISHED)
    assert ai == [message.id]


async def test_nothing_goes_out_past_the_24_hours(shop, work):
    await shop.flow(
        {"rest": (g.WAIT, {"minutes": 60}), "more": _text("¿Seguís ahí?")},
        [("start", "rest"), ("rest", "more")],
    )
    await shop.says("precio")
    await work()
    await _later(shop, 25)
    await work()
    assert shop.sent == []
    assert await shop.run() == (ENDED, WINDOW)
    assert any("24 h" in line for line in await shop.lines())


# ---------------------------------------------------------------------------
# Conditions and actions
# ---------------------------------------------------------------------------
async def _which_way(shop: Shop, work: Any, **condition: Any) -> str:
    """The exit a condition takes for somebody who says «precio de Excel»."""
    await shop.flow(
        {"if": (g.CONDITION, condition), "yes": _text("sí"), "no": _text("no")},
        [("start", "if"), ("if.yes", "yes"), ("if.no", "no")],
    )
    await shop.says("precio de Excel")
    await work()
    return shop.texts()[-1]


async def test_a_condition_on_what_they_said(shop, work):
    assert await _which_way(shop, work, test=g.TEST_WORDS, words=["excel"]) == "sí"


async def test_a_condition_on_what_they_didnt_say(shop, work):
    assert await _which_way(shop, work, test=g.TEST_WORDS, words=["inglés"]) == "no"


async def test_a_condition_on_a_label(shop, work):
    await shop.says("hola")
    conversation = await shop.conversation()
    conversation.cached_label_list = "interesado, vip"
    await shop.session.flush()
    assert await _which_way(shop, work, test=g.TEST_LABEL, value="VIP") == "sí"


async def _stages(shop: Shop) -> None:
    await save_settings(shop.session, account_id=shop.account_id, enabled=True, stages=None)


async def test_a_condition_on_the_stage(shop, work):
    # A first message puts them in the default one.
    await _stages(shop)
    first = stages_of(None)[0]["key"]
    assert await _which_way(shop, work, test=g.TEST_STAGE, value=first) == "sí"


async def test_a_condition_on_the_opening_hours(shop, work):
    shop.inbox.working_hours_enabled = True
    shop.session.add(shop.inbox)
    for row in (
        await shop.session.exec(select(WorkingHour).where(WorkingHour.inbox_id == shop.inbox_id))
    ).all():
        row.closed_all_day, row.open_all_day = True, False
        shop.session.add(row)
    await shop.session.flush()
    assert await _which_way(shop, work, test=g.TEST_OPEN) == "no"


async def test_the_actions(shop, work, ai):
    bot = await _ai_bot(shop)
    await _stages(shop)
    team = Team(account_id=shop.account_id, name="ventas")
    shop.session.add(team)
    await shop.session.flush()
    stage = stages_of(None)[1]["key"]
    does = [
        {"do": g.DO_ADD_LABEL, "value": "interesado"},
        {"do": g.DO_ADD_LABEL, "value": "vip"},
        {"do": g.DO_REMOVE_LABEL, "value": "vip"},
        {"do": g.DO_SET_STAGE, "value": stage},
        {"do": g.DO_SET_STAGE, "value": "no-such-stage"},
        {"do": g.DO_PRIVATE_NOTE, "value": "Preguntó el precio"},
        {"do": g.DO_OPPORTUNITY, "value": "Curso"},
        {"do": g.DO_OPPORTUNITY, "value": "Otra"},
        {"do": g.DO_ASSIGN_TEAM, "value": team.id},
        {"do": g.DO_ASSIGN_AGENT, "value": shop.owner.user.id},
    ]
    names = [f"do{i}" for i in range(len(does))]
    await shop.flow(
        {**{n: (g.ACTION, d) for n, d in zip(names, does, strict=True)}, "end": _text("Listo")},
        list(zip(["start", *names], [*names, "end"], strict=True)),
    )
    await shop.says("precio")
    assert (await shop.conversation()).assignee_agent_bot_id == bot.id
    await work()

    conversation = await shop.conversation()
    assert conversation.cached_label_list == "interesado"
    assert (conversation.assignee_id, conversation.team_id) == (shop.owner.user.id, team.id)
    assert conversation.assignee_agent_bot_id is None
    info = await contact_stage(
        shop.session, account_id=shop.account_id, contact_id=conversation.contact_id
    )
    assert info["stage"]["key"] == stage
    notes = await shop.session.exec(
        select(Message.content).where(
            Message.conversation_id == conversation.id, col(Message.private).is_(True)
        )
    )
    assert notes.all() == ["Preguntó el precio"]
    sales = await shop.session.exec(
        select(CrmOpportunity).where(CrmOpportunity.account_id == shop.account_id)
    )
    assert [(s.title, s.contact_id) for s in sales.all()] == [("Curso", conversation.contact_id)]
    # One that couldn't be done didn't stop the rest.
    assert shop.texts() == ["Listo"]
    assert await shop.run() == (ENDED, FINISHED)
    assert ai == []


async def test_handing_it_to_the_ai(shop, work, ai):
    await shop.says("hola")
    bot = await _ai_bot(shop)
    await shop.flow({"ai": (g.ACTION, {"do": g.DO_HAND_TO_AI})}, [("start", "ai")])
    message = await shop.says("precio")
    assert ai == []
    await work()
    assert (await shop.conversation()).assignee_agent_bot_id == bot.id
    assert set(ai) == {message.id}


async def test_actions_only_leave_the_answer_to_the_ai(shop, work, ai):
    await _ai_bot(shop)
    await shop.flow(
        {"label": (g.ACTION, {"do": g.DO_ADD_LABEL, "value": "interesado"})}, [("start", "label")]
    )
    message = await shop.says("precio")
    await work()
    assert ai == [message.id]


# ---------------------------------------------------------------------------
# When something breaks
# ---------------------------------------------------------------------------
async def test_a_message_that_didnt_go_out_ends_it(shop, work, ai):
    await _ai_bot(shop)
    await _menu(shop)
    shop.refuse = True
    message = await shop.says("precio")
    await work()
    assert await shop.run() == (ENDED, FAILED)
    # They got nothing: the AI answers them.
    assert ai == [message.id]


async def test_the_cap_on_whatsapp_leaves_it_to_the_team(shop, work, ai, db_session):
    from app.domains.ai_agent.service import answer
    from app.domains.usage.limits import set_limit
    from app.domains.usage.models import UsageRecord

    await _ai_bot(shop)
    await _menu(shop)
    await shop.says("precio")
    await work()
    db_session.add(  # The free ones of the month ran out: Meta charges the next.
        UsageRecord(
            account_id=shop.account_id,
            kind="whatsapp",
            occurred_at=datetime.now(UTC),
            inbox_id=shop.inbox_id,
            category="service",
            pricing_type="regular",
        )
    )
    await set_limit(db_session, shop.account_id, "whatsapp", 0)
    await db_session.commit()
    tap = await shop.taps("Excel")
    await work()
    assert shop.texts() == ["¿Qué curso?"]
    assert await shop.run() == (ENDED, FAILED)
    # The AI's wouldn't go out either.
    assert ai == [tap.id]
    assert (await shop.conversation()).status == CONVERSATION_STATUS_PENDING
    await answer(db_session, conversation_id=tap.conversation_id, message_id=tap.id)
    assert (await shop.conversation()).status == CONVERSATION_STATUS_OPEN


async def test_one_that_breaks_ends_there_and_the_rest_go_on(shop, work, monkeypatch, ai):
    await _ai_bot(shop)
    broken = await shop.flow({"hi": _text("Hola")}, [("start", "hi")], words=("roto",))
    await _menu(shop)
    from app.domains.flows import messages

    real = messages.params

    def params(node: Any, *args: Any, **kwargs: Any) -> Any:
        if kwargs["more"]["flow"]["id"] == broken.id:
            raise RuntimeError("boom")
        return real(node, *args, **kwargs)

    monkeypatch.setattr(messages, "params", params)
    message = await shop.says("roto")
    await shop.says("precio", sender="59899333444")
    await work()
    assert [(r.status, r.reason) for r in await shop.runs()] == [(ENDED, FAILED), (WAITING, None)]
    # The customer isn't left without an answer.
    assert ai == [message.id]


async def test_one_worker_at_a_time_and_a_dead_one_is_replaced(shop, work, db_session):
    await _menu(shop)
    await shop.says("precio")
    run = (await shop.runs())[0]
    # Somebody has it.
    run.resume_at = datetime.now(UTC) + engine.LEASE
    await db_session.commit()
    await engine.advance(db_session, run.id)
    assert await work() == 0 and shop.sent == []
    # And it never came back.
    run.resume_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    assert await work() == 1
    assert len(shop.sent) == 1


async def test_a_worker_that_stops_half_way(shop, work, meta):
    """An update of the server: what was going out goes out, and the next
    worker goes on at once."""
    await shop.flow({"one": _text("Uno"), "two": _text("Dos")}, [("start", "one"), ("one", "two")])
    going_out = asyncio.Event()

    async def slowly(request: httpx.Request) -> httpx.Response:
        going_out.set()
        await asyncio.sleep(0.05)
        return shop.answers(request)

    meta.post(url__regex=r"https://graph\.facebook\.com/[^/]+/PNFLOW/messages").mock(
        side_effect=slowly
    )
    await shop.says("precio")
    run_id = (await shop.runs())[0].id
    await shop.session.commit()

    job = asyncio.create_task(run_flow_task({}, run_id))
    await going_out.wait()
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    await wait_for_pending_sends()
    assert shop.texts() == ["Uno"]

    assert await work() == 1
    assert shop.texts() == ["Uno", "Dos"]
    assert await shop.run() == (ENDED, FINISHED)


async def test_blocks_that_never_end_are_cut(shop, work, monkeypatch):
    monkeypatch.setattr(engine, "MAX_STEPS", 2)
    names = ["m0", "m1", "m2", "m3"]
    await shop.flow({n: _text(n) for n in names}, list(zip(["start", *names], names, strict=False)))
    await shop.says("precio")
    await work()
    assert shop.texts() == ["m0", "m1"]
    assert await shop.run() == (ENDED, STEPS)


# ---------------------------------------------------------------------------
# WhatsApp and Instagram
# ---------------------------------------------------------------------------
async def test_a_list_a_link_and_an_image_on_whatsapp(shop, work, monkeypatch):
    monkeypatch.setattr(
        "app.domains.conversations.attachments_router.public_attachment_url",
        lambda attachment_id: f"https://alo.example.com/a/{attachment_id}",
    )
    options = [{"id": f"o{i}", "title": f"Curso {i}"} for i in range(5)]
    await shop.flow(
        {
            "list": _text("Elegí", options=options),
            "photo": _asks("Así es", "Lo quiero"),
            "link": _text(
                "Pagá acá", buttons=[{"id": "u", "title": "Pagar", "url": "https://x.uy/p"}]
            ),
        },
        [("start", "list"), ("list.o3", "photo"), ("photo.a", "link")],
    )
    flow = (
        await shop.session.exec(
            select(FlowVersion).where(FlowVersion.account_id == shop.account_id)
        )
    ).one()
    graph = json.loads(json.dumps(flow.graph))
    g.find(graph, "photo")["data"]["image"] = "https://alo.example.com/foto.jpg"
    flow.graph = graph
    await shop.session.flush()

    await shop.says("precio")
    await work()
    listed = shop.sent[0]["interactive"]
    assert (listed["type"], listed["action"]["button"]) == ("list", "Ver opciones")
    assert [r["title"] for r in listed["action"]["sections"][0]["rows"]] == [
        o["title"] for o in options
    ]

    await shop.taps("Curso 3")
    await work()
    photo = shop.sent[1]["interactive"]
    assert photo["type"] == "button"
    assert photo["header"]["image"]["link"].startswith("https://alo.example.com/a/")
    assert photo["body"] == {"text": "Así es"}

    await shop.taps("Lo quiero")
    await work()
    link = shop.sent[2]["interactive"]
    assert link["type"] == "cta_url"
    assert link["action"]["parameters"] == {"display_text": "Pagar", "url": "https://x.uy/p"}
    # A link brings no answer: the flow doesn't wait for one.
    assert await shop.run() == (ENDED, FINISHED)


async def test_instagram_goes_the_same_way(insta, work, monkeypatch):
    await _menu(insta)
    await insta.says("precio", sender="IGSID-1")
    await work()
    assert insta.texts() == ["¿Qué curso?"]
    assert [b[1] for b in insta.buttons()] == ["Excel", "Inglés"]
    await insta.taps("Excel", sender="IGSID-1")
    await work()
    assert insta.texts()[-1] == "Excel sale 100"
    assert await insta.run() == (ENDED, FINISHED)


async def test_instagram_options_come_back_as_what_they_say(insta, work):
    await insta.flow(
        {"ask": _text("¿Turno?", options=[{"id": "m", "title": "Mañana"}]), "ok": _text("Anotado")},
        [("start", "ask"), ("ask.m", "ok")],
    )
    await insta.says("precio", sender="IGSID-1")
    await work()
    assert [r["title"] for r in insta.sent[0]["message"]["quick_replies"]] == ["Mañana"]
    await insta.says("Mañana", sender="IGSID-1")
    await work()
    assert insta.texts()[-1] == "Anotado"


async def test_our_own_echo_isnt_a_person_and_the_phones_is(insta, work, monkeypatch):
    monkeypatch.setattr(get_settings(), "meta_instagram_app_id", "777")
    await _menu(insta)
    await insta.says("precio", sender="IGSID-1")
    await work()

    async def echo(**more: Any) -> None:
        message = {"mid": f"echo.{next(_ids)}", "text": "Hola", "is_echo": True, **more}
        await insta.instagram_event(insta.channel.instagram_id, "IGSID-1", {"message": message})
        await insta.session.commit()

    await echo(app_id="777")
    assert await insta.run() == (WAITING, None)
    await echo()  # From the Instagram app.
    assert await insta.run() == (ENDED, PERSON)


async def test_somebody_elses_button_is_not_ours(insta, work, db_session, meta):
    """The number in the payload is of another account's flow."""
    other = await _shop(db_session, "-other", g.INSTAGRAM)
    await _menu(insta)
    await insta.says("precio", sender="IGSID-1")
    await work()
    other.sent = insta.sent
    await other.taps("Excel", sender="IGSID-1")
    await work()
    assert len(insta.sent) == 1
    assert await insta.run() == (WAITING, None)


@pytest.mark.parametrize(("follows", "said"), [(True, "sí"), (False, "no"), (None, "no")])
async def test_whether_they_follow_the_account(insta, work, meta, follows, said):
    answer = (
        httpx.Response(200, json={"is_user_follow_business": follows})
        if follows is not None
        else httpx.Response(400, json={"error": {"code": 230}})
    )
    asked = meta.get(url__regex=r"https://graph\.\w+\.com/[^/]+/59899111222.*").mock(
        return_value=answer
    )
    assert await _which_way(insta, work, test=g.TEST_FOLLOWS) == said
    assert asked.called


# ---------------------------------------------------------------------------
# The rest of the system
# ---------------------------------------------------------------------------
async def test_merging_contacts_keeps_their_flows(shop, work):
    await _menu(shop)
    await shop.says("precio")
    await work()
    old = await shop.session.get(Contact, (await shop.conversation()).contact_id)
    new = Contact(account_id=shop.account_id, name="Ana Pérez")
    shop.session.add(new)
    await shop.session.flush()
    await ContactMergeAction(
        shop.session, account_id=shop.account_id, base=new, mergee=old
    ).perform()
    await shop.session.commit()
    assert [r.contact_id for r in await shop.runs()] == [new.id]
    await shop.taps("Excel")
    await work()
    assert shop.texts()[-1] == "Excel sale 100"


def test_who_counts_as_the_team():
    def said(**more: Any) -> bool:
        message = SimpleNamespace(
            message_type=MESSAGE_TYPE_OUTGOING,
            private=False,
            content_type=0,
            sender_type="User",
            content_attributes={},
            additional_attributes={},
        )
        message.__dict__.update(more)
        return engine.by_the_team(message)

    assert said()
    assert said(sender_type=None, content_attributes={"external_echo": True})
    assert not said(private=True)
    assert not said(sender_type="AgentBot")
    assert not said(sender_type=None)
    assert not said(message_type=MESSAGE_TYPE_INCOMING)
    assert not said(content_attributes={"automation_rule_id": 3})
    assert not said(
        sender_type=None, content_attributes={"external_echo": True, "automation": True}
    )
