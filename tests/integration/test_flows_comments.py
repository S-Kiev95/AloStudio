"""F25 — the answers to Instagram comments: the queue that sends them until
Instagram takes them, and the flows a comment starts. Graph mocked."""

# ruff: noqa: F811  (fixtures of the engine's tests)

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from itertools import count
from typing import Any

import httpx
import pytest
from sqlmodel import col, select

from app.domains.contacts.models import Contact, ContactInbox
from app.domains.conversations.models import MESSAGE_TYPE_OUTGOING, Message
from app.domains.flows import comments as flows
from app.domains.flows import engine
from app.domains.flows import graph as g
from app.domains.flows.models import (
    ENDED,
    FAILED,
    FINISHED,
    PERSON,
    REPLACED,
    SLEEPING,
    STOPPED,
    WAITING,
    FlowStep,
)
from app.domains.instagram import comment_queue
from app.domains.instagram.models import InstagramComment, InstagramCommentSend, InstagramPost
from app.domains.instagram.post_autoreply_models import (
    DELIVERY_DM,
    DELIVERY_PUBLIC,
    InstagramPostAutoreply,
)
from app.domains.instagram.webhook_changes import process_instagram_changes
from app.workers.instagram_autoreply import send_due_comment_answers_task
from tests.integration.test_flows_engine import (  # noqa: F401
    Shop,
    _ai_bot,
    _asks,
    _later,
    _menu,
    _text,
    ai,
    insta,
    meta,
    work,
)

pytestmark = pytest.mark.integration

ANA = "IGSID-1"
_ids = count(1)


class Meta:
    """What Instagram says to each answer: an error code while there are
    any left, and then yes."""

    def __init__(self, shop: Shop) -> None:
        self.shop, self.errors = shop, list[int]()
        self.asked: list[dict[str, Any]] = []  # Private ones, taken or not.
        self.public: list[tuple[str, str]] = []
        self.published: dict[str, datetime] = {}
        self.looked = 0

    def _error(self) -> httpx.Response | None:
        if not self.errors:
            return None
        code = self.errors.pop(0)
        if code == 0:
            raise httpx.ConnectError("cut")
        return httpx.Response(400, json={"error": {"message": "No se puede", "code": code}})

    def private(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(json.loads(request.content))
        return self._error() or self.shop.answers(request)

    def reply(self, request: httpx.Request) -> httpx.Response:
        error = self._error()
        if error is not None:
            return error
        text = httpx.QueryParams(request.content.decode())["message"]
        self.public.append((request.url.path.split("/")[-2], text))
        return httpx.Response(200, json={"id": f"R{next(_ids)}"})

    def media(self, request: httpx.Request) -> httpx.Response:
        """Its posts. Nobody's name."""
        wanted = request.url.path.split("/")[-1]
        if wanted not in ("media", *self.published):
            return httpx.Response(400, json={"error": {"code": 100}})
        error = self._error()
        if error is not None:
            return error
        rows = {
            media_id: {"id": media_id, "timestamp": f"{at:%Y-%m-%dT%H:%M:%S}+0000"}
            for media_id, at in self.published.items()
        }
        if wanted == "media":
            return httpx.Response(200, json={"data": list(rows.values())})
        self.looked += 1
        return httpx.Response(200, json=rows[wanted])


@pytest.fixture
def graph(insta: Shop, meta: Any, monkeypatch: Any) -> Meta:
    made = Meta(insta)
    meta.routes.clear()
    meta.post(url__regex=r".*/messages(\?.*)?$").mock(side_effect=made.private)
    meta.post(url__regex=r".*/replies$").mock(side_effect=made.reply)
    meta.get(url__regex=r"https://graph\..*").mock(side_effect=made.media)
    monkeypatch.setattr(
        "app.workers.instagram_autoreply.enqueue_after_commit", lambda _session, _send_id: None
    )
    monkeypatch.setattr("app.workers.due.AT_ONCE", 1)  # They share a connection.
    flows._older.clear()
    return made


# ---------------------------------------------------------------------------
# Comments and what comes out
# ---------------------------------------------------------------------------
async def _comment(
    shop: Shop, text: str, *, who: str = ANA, post: str = "111", **media: Any
) -> str:
    comment_id = f"C{next(_ids)}"
    shop.authors[comment_id] = who
    value = {
        "id": comment_id,
        "text": text,
        "from": {"id": who, "username": "ana"},
        "media": {"id": post, **media},
    }
    entry = {"id": shop.channel.instagram_id, "changes": [{"field": "comments", "value": value}]}
    await process_instagram_changes(shop.session, payload={"object": "instagram", "entry": [entry]})
    await shop.session.commit()
    return comment_id


async def _tick(shop: Shop) -> int:
    await shop.session.commit()
    return await send_due_comment_answers_task({})


async def _sends(shop: Shop) -> list[InstagramCommentSend]:
    rows = await shop.session.exec(
        select(InstagramCommentSend)
        .where(InstagramCommentSend.account_id == shop.account_id)
        .order_by(col(InstagramCommentSend.id))
        .execution_options(populate_existing=True)
    )
    return list(rows.all())


async def _time_comes(shop: Shop) -> None:
    for send in await _sends(shop):
        if send.next_attempt_at is not None:
            send.next_attempt_at = datetime.now(UTC)
            shop.session.add(send)
    await shop.session.commit()


async def _said(shop: Shop) -> list[Message]:
    rows = await shop.session.exec(
        select(Message)
        .where(Message.account_id == shop.account_id, Message.message_type == MESSAGE_TYPE_OUTGOING)
        .order_by(col(Message.id))
        .execution_options(populate_existing=True)
    )
    return list(rows.all())


async def _rule(shop: Shop, delivery: str, *, post: str = "111") -> None:
    """The rule of a post: «info» gets the link."""
    row = InstagramPost(
        account_id=shop.account_id,
        inbox_id=shop.inbox_id,
        channel_instagram_id=shop.channel.id,
        media_type="IMAGE",
        source={"image_url": "https://cdn.example.com/a.jpg"},
        state="published",
        ig_media_id=post,
    )
    shop.session.add(row)
    await shop.session.flush()
    shop.session.add(
        InstagramPostAutoreply(
            account_id=shop.account_id,
            post_id=row.id,
            match_type="keyword",
            keywords="info",
            reply_text="Acá va el link",
            delivery=delivery,
            enabled=True,
        )
    )
    await shop.session.flush()


# ---------------------------------------------------------------------------
# The queue
# ---------------------------------------------------------------------------
async def test_a_rules_private_answer_goes_out_and_is_kept(insta, graph, delivered):
    await _rule(insta, DELIVERY_DM)
    comment_id = await _comment(insta, "Info!")
    assert await _tick(insta) == 1

    assert insta.sent == [
        {"recipient": {"comment_id": comment_id}, "message": {"text": "Acá va el link"}}
    ]
    (send,) = await _sends(insta)
    assert send.sent_at is not None
    assert (send.next_attempt_at, send.attempts, send.error) == (None, 1, None)
    (message,) = await _said(insta)
    assert message.content == "Acá va el link"
    assert message.content_attributes["automation"] == "instagram_comment_autoreply"
    # Once is enough.
    assert await _tick(insta) == 0


async def test_a_private_answer_is_tried_again(insta, graph, delivered):
    await _rule(insta, DELIVERY_DM)
    await _comment(insta, "info")
    # A cut, too many at once, and Meta's own fault.
    graph.errors = [0, 613, 2]
    waits = []
    for _ in range(3):
        assert await _tick(insta) == 1
        (send,) = await _sends(insta)
        assert send.sent_at is None
        waits.append(round((send.next_attempt_at - datetime.now(UTC)).total_seconds() / 60))
        assert await _tick(insta) == 0  # Not yet.
        await _time_comes(insta)
    assert waits == [2, 4, 8]

    await _tick(insta)
    (send,) = await _sends(insta)
    assert send.sent_at is not None and send.error is None
    assert insta.texts() == ["Acá va el link"]


async def test_what_instagram_will_never_take_is_given_up(insta, graph, delivered):
    await _rule(insta, DELIVERY_DM)
    await _comment(insta, "info")
    graph.errors = [100]
    await _tick(insta)
    (send,) = await _sends(insta)
    assert (send.sent_at, send.next_attempt_at, send.error) == (None, None, "No se puede")


async def test_a_private_answer_has_seven_days(insta, graph, delivered):
    await _rule(insta, DELIVERY_DM)
    comment_id = await _comment(insta, "info")
    comment = (
        await insta.session.exec(
            select(InstagramComment).where(InstagramComment.ig_comment_id == comment_id)
        )
    ).one()
    comment.ig_created_at = datetime.now(UTC) - timedelta(days=7)
    insta.session.add(comment)
    graph.errors = [190]
    await _tick(insta)
    (send,) = await _sends(insta)
    assert (send.sent_at, send.next_attempt_at) == (None, None)


@pytest.mark.parametrize(("code", "again"), [(4, True), (0, False), (2, False), (190, False)])
async def test_a_public_answer_only_again_for_too_many(insta, graph, delivered, code, again):
    """After a cut it may be there already."""
    await _rule(insta, DELIVERY_PUBLIC)
    comment_id = await _comment(insta, "info")
    graph.errors = [code]
    await _tick(insta)
    (send,) = await _sends(insta)
    assert send.sent_at is None
    assert (send.next_attempt_at is not None) is again
    await _time_comes(insta)
    await _tick(insta)
    assert graph.public == ([(comment_id, "Acá va el link")] if again else [])


async def test_a_public_answer_isnt_repeated_if_the_worker_dies(
    insta, graph, delivered, monkeypatch
):
    await _rule(insta, DELIVERY_PUBLIC)
    await _comment(insta, "info")

    async def dies(*_args: Any, **_more: Any) -> None:
        raise RuntimeError("out of memory")

    monkeypatch.setattr(comment_queue, "create_reply", dies)
    assert await _tick(insta) == 1
    monkeypatch.undo()
    await _time_comes(insta)
    assert await _tick(insta) == 0


async def test_so_many_private_answers_an_hour(insta, graph, delivered, monkeypatch):
    monkeypatch.setattr(comment_queue, "PER_HOUR", 2)
    await _rule(insta, DELIVERY_DM)
    for who in ("a", "b", "c"):
        await _comment(insta, "info", who=who)
    await _tick(insta)
    first, _, last = await _sends(insta)
    assert len(insta.sent) == 2
    assert last.next_attempt_at == first.sent_at + timedelta(hours=1)
    assert last.attempts == 0

    first.sent_at -= timedelta(hours=1)
    insta.session.add(first)
    await insta.session.commit()
    await _time_comes(insta)
    await _tick(insta)
    assert len(insta.sent) == 3


# ---------------------------------------------------------------------------
# A flow
# ---------------------------------------------------------------------------
def _on_comment(**more: Any) -> dict[str, Any]:
    return {"on": g.ON_COMMENT, "post": g.POST_ANY, "words": (), **more}


async def test_a_comment_starts_it_and_a_tap_goes_on(insta, graph, work):
    flow = await _menu(insta, **_on_comment(words=("info",), public_replies=["¡Te escribimos!"]))
    await _rule(insta, DELIVERY_PUBLIC)
    comment_id = await _comment(insta, "INFO por favor")
    (run,) = await insta.runs()
    assert (run.status, run.contact_id, run.conversation_id) == (WAITING, None, None)

    assert await _tick(insta) == 1
    (body,) = insta.sent
    assert body["recipient"] == {"comment_id": comment_id}
    step = (
        await insta.session.exec(select(FlowStep).where(FlowStep.account_id == insta.account_id))
    ).one()
    assert insta.buttons() == [(f"flow:{step.id}:a", "Excel"), (f"flow:{step.id}:b", "Inglés")]
    (message,) = await _said(insta)
    assert (step.message_id, message.content) == (message.id, "¿Qué curso?")
    assert message.content_attributes["flow"] == {"id": flow.id, "name": "Precios"}
    assert [b["title"] for b in message.content_attributes["instagram_buttons"]] == [
        "Excel",
        "Inglés",
    ]
    (run,) = await insta.runs()
    assert (run.status, run.conversation_id) == (WAITING, message.conversation_id)
    assert run.contact_id is not None

    # Under the comment, once the private one is out; the post's rule, never.
    assert graph.public == []
    assert await _tick(insta) == 1
    assert graph.public == [(comment_id, "¡Te escribimos!")]
    assert await _tick(insta) == 0

    await insta.taps("Inglés", of=0, sender=ANA)
    await work()
    assert insta.texts()[-1] == "Inglés sale 200"
    assert await insta.run() == (ENDED, FINISHED)


async def test_in_words_when_instagram_refuses_the_buttons(insta, graph, work):
    await insta.flow(
        {
            "menu": _text(
                "¿Qué curso?",
                buttons=[
                    {"id": "a", "title": "Excel"},
                    {"id": "web", "title": "Ver todos", "url": "https://x.uy/cursos"},
                ],
            ),
            "excel": _text("Excel sale 100"),
        },
        [("start", "menu"), ("menu.a", "excel")],
        **_on_comment(),
    )
    await _comment(insta, "info")
    graph.errors = [100]
    await _tick(insta)

    assert len(graph.asked) == 2
    (message,) = await _said(insta)
    assert insta.texts() == [message.content]
    text, link, words = message.content.split("\n\n")
    assert (text, link) == ("¿Qué curso?", "Ver todos: https://x.uy/cursos")
    assert "«Excel»" in words
    assert "instagram_buttons" not in message.content_attributes
    await insta.says("excel", sender=ANA)
    await work()
    assert insta.texts()[-1] == "Excel sale 100"


async def test_too_many_at_once_keeps_the_buttons(insta, graph, delivered):
    await _menu(insta, **_on_comment())
    await _comment(insta, "info")
    graph.errors = [4]
    await _tick(insta)
    assert len(graph.asked) == 1
    await _time_comes(insta)
    await _tick(insta)
    assert [title for _, title in insta.buttons()] == ["Excel", "Inglés"]


async def test_nothing_to_wait_for_ends_it(insta, graph, delivered):
    await insta.flow({"link": _text("x.uy/menu")}, [("start", "link")], **_on_comment())
    await _comment(insta, "info")
    await _tick(insta)
    assert await insta.run() == (ENDED, FINISHED)


async def test_without_buttons_it_goes_on_when_they_write(insta, graph, work, ai):
    """And the AI answers what they wrote, that nobody had asked them."""
    await insta.flow(
        {
            "link": _text("x.uy/menu"),
            "wait": (g.WAIT, {"minutes": 60}),
            "ask": _text("¿Pudiste verlo?"),
        },
        [("start", "link"), ("link", "wait"), ("wait", "ask")],
        **_on_comment(),
    )
    await _ai_bot(insta)
    await _comment(insta, "info")
    await _tick(insta)
    await work()
    assert await insta.run() == (WAITING, None)

    message = await insta.says("¿Tienen opción vegana?", sender=ANA)
    assert ai == []
    await work()
    assert await insta.run() == (SLEEPING, None)
    assert ai == [message.id]
    await _later(insta, 1)
    await work()
    assert insta.texts() == ["x.uy/menu", "¿Pudiste verlo?"]


async def test_which_flow_takes_it(insta, graph, delivered):
    async def named(name: str, **more: Any) -> None:
        flow = await insta.flow({"m": _text(name)}, [("start", "m")], **_on_comment(**more))
        flow.name = name

    await named("cualquiera")
    await named("cualquiera, info", words=("info",))
    await named("esta", post="111")
    await named("esta, info", post="111", words=("info",))

    async def taken(text: str, **more: Any) -> str:
        await _comment(insta, text, who=f"W{next(_ids)}", **more)
        await _tick(insta)
        return insta.texts()[-1]

    assert await taken("info") == "esta, info"
    assert await taken("hola") == "esta"
    assert await taken("info", post="222") == "cualquiera, info"
    assert await taken("👏", post="222") == "cualquiera"
    # On the ad made from that post.
    assert await taken("hola", post="999", original_media_id="111") == "esta"


async def test_what_no_flow_takes(insta, graph, delivered):
    await insta.flow({"m": _text("Hola")}, [("start", "m")], **_on_comment(words=("info",)))
    await _comment(insta, "¡Qué lindo!")
    await _comment(insta, "info", who=insta.channel.instagram_id)  # Our own.
    blocked = Contact(account_id=insta.account_id, name="Ana", blocked=True)
    insta.session.add(blocked)
    await insta.session.flush()
    insta.session.add(
        ContactInbox(contact_id=blocked.id, inbox_id=insta.inbox_id, source_id="blocked")
    )
    await insta.session.flush()
    await _comment(insta, "info", who="blocked")
    assert await insta.runs() == []
    # The same comment again, as Meta repeats them.
    await _comment(insta, "info")
    assert len(await insta.runs()) == 1


@pytest.mark.parametrize(("words", "times"), [((), 1), (("info",), 5)])
async def test_so_many_times_a_day_for_each_person(insta, graph, delivered, words, times):
    await insta.flow({"m": _text("Hola")}, [("start", "m")], **_on_comment(words=words))
    for _ in range(times + 1):
        await _comment(insta, "info")
    await _comment(insta, "info", who="Beto")
    assert len(await insta.runs()) == times + 1


async def test_giving_up_ends_it_and_says_nothing_under_the_comment(insta, graph, delivered):
    await _menu(insta, **_on_comment(public_replies=["¡Te escribimos!"]))
    await _comment(insta, "info")
    graph.errors = [100, 100]
    await _tick(insta)
    assert await insta.run() == (ENDED, FAILED)
    await _time_comes(insta)
    assert await _tick(insta) == 0
    assert (insta.sent, graph.public) == ([], [])


async def test_a_flow_stopped_meanwhile_sends_nothing(insta, graph, delivered):
    await _menu(insta, **_on_comment())
    await _comment(insta, "info")
    (run,) = await insta.runs()
    await engine.end(insta.session, run, STOPPED)
    assert await _tick(insta) == 1
    assert graph.asked == []
    assert await insta.run() == (ENDED, STOPPED)
    assert await _tick(insta) == 0


async def test_somebody_of_the_team_is_with_them(insta, graph, work):
    await _menu(insta, **_on_comment())
    await insta.says("Hola", sender=ANA)
    await insta.person_says("Hola, soy Marta")
    await _comment(insta, "info")
    await _tick(insta)
    assert insta.texts()[-1] == "¿Qué curso?"
    assert await insta.run() == (ENDED, PERSON)


async def test_it_takes_the_place_of_another_flow(insta, graph, work):
    await _menu(insta)
    await insta.says("precio", sender=ANA)
    await work()
    await _menu(insta, **_on_comment())
    await _comment(insta, "info")
    await _tick(insta)
    before, now = await insta.runs()
    assert (before.status, before.reason) == (ENDED, REPLACED)
    assert (now.status, now.conversation_id) == (WAITING, before.conversation_id)


async def test_a_tap_before_we_know_it_went_out(insta, graph, work, monkeypatch):
    await _menu(insta, **_on_comment())
    await _comment(insta, "info")
    late: list[tuple[Any, ...]] = []

    async def slow(*args: Any) -> None:
        late.append(args[1:])

    monkeypatch.setattr(comment_queue, "_file", slow)
    await _tick(insta)
    monkeypatch.undo()
    await insta.taps("Excel", sender=ANA)
    (run,) = await insta.runs()
    assert run.conversation_id is not None

    await comment_queue._file(insta.session, *late[0])
    (now,) = await insta.runs()
    assert (now.status, now.conversation_id) == (run.status, run.conversation_id)
    step = await insta.session.get(FlowStep, late[0][0].flow_step_id, populate_existing=True)
    assert step.message_id is not None


# -- «the next post» --------------------------------------------------------
async def test_the_next_post_is_the_first_one_after(insta, graph, delivered):
    flow = await insta.flow({"m": _text("Hola")}, [("start", "m")], **_on_comment(post=g.POST_NEXT))
    now = datetime.now(UTC)
    graph.published = {"111": now - timedelta(days=2)}
    await _comment(insta, "info")
    await _comment(insta, "info", who="Beto")
    # An older one, asked once.
    assert (graph.looked, await insta.runs()) == (1, [])

    graph.published |= {"222": now + timedelta(hours=1), "333": now + timedelta(hours=2)}
    # Nobody commented the next one yet: this is the one after.
    await _comment(insta, "info", post="333")
    await insta.session.refresh(flow)
    assert (flow.next_media_id, await insta.runs()) == ("222", [])
    await _comment(insta, "info", post="222")
    assert len(await insta.runs()) == 1
    assert graph.looked == 2


async def test_instagram_doesnt_say_which_one_is_next(insta, graph, delivered):
    await insta.flow({"m": _text("Hola")}, [("start", "m")], **_on_comment(post=g.POST_NEXT))
    await _rule(insta, DELIVERY_PUBLIC)
    graph.published = {"111": datetime.now(UTC) + timedelta(hours=1)}
    graph.errors = [190]
    await _comment(insta, "info")
    assert await insta.runs() == []
    assert [send.delivery for send in await _sends(insta)] == [DELIVERY_PUBLIC]
    # The next comment asks again.
    await _comment(insta, "info", who="Beto")
    assert len(await insta.runs()) == 1
