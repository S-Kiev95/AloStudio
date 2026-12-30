"""F25 — drawing, publishing, pausing and deleting flows over HTTP, and what
customers get meanwhile. Graph mocked."""

# ruff: noqa: F811  (fixtures of the engine's tests)

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlmodel import col, select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.db import get_session
from app.core.storage import object_url
from app.domains.flows import graph as g
from app.domains.flows import service as svc
from app.domains.flows.models import (
    ENDED,
    FINISHED,
    STOPPED,
    Flow,
    FlowRun,
    FlowStep,
    FlowVersion,
)
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.instagram.models import InstagramCommentSend
from app.domains.lifecycle.service import save_settings, stages_of
from app.domains.teams.models import Team
from app.domains.users.models import AccountUser, User
from app.main import app
from tests.integration.test_flows_comments import _comment, _tick, graph  # noqa: F401
from tests.integration.test_flows_engine import (  # noqa: F401
    Shop,
    _ai_bot,
    _shop,
    ai,
    insta,
    meta,
    shop,
    work,
)

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# The panel
# ---------------------------------------------------------------------------
class Panel:
    """What an administrator does with the flows of an account."""

    def __init__(self, client: AsyncClient, shop: Shop, headers: dict[str, str]) -> None:
        self.client, self.shop, self.headers = client, shop, headers
        self.url = f"/api/v1/accounts/{shop.account_id}/flows"

    async def ask(self, method: str, path: str = "", status: int = 200, **body: Any) -> Any:
        """``path`` after the flows' own; ``body`` goes as JSON."""
        answer = await self.client.request(
            method, self.url + path, headers=self.headers, json=body or None
        )
        assert answer.status_code == status, answer.text
        return answer.json()

    async def draw(self, draft: dict[str, Any], **more: Any) -> dict[str, Any]:
        body = {"name": "Precios", "inbox_id": self.shop.inbox_id, "draft": draft, **more}
        return await self.ask("POST", **body)

    async def publish(self, flow: dict[str, Any], **changes: Any) -> dict[str, Any]:
        if changes:
            await self.ask("PATCH", f"/{flow['id']}", **changes)
        return await self.ask("POST", f"/{flow['id']}/publish")

    async def refused(self, flow: dict[str, Any], what: str = "publish") -> list[dict[str, Any]]:
        """What there is to fix."""
        answer = await self.ask("POST", f"/{flow['id']}/{what}", status=422)
        assert answer["code"] == "to_fix"
        return answer["to_fix"]


async def _headers(session: Any, user: User) -> dict[str, str]:
    headers, tokens = create_new_auth_token(user_tokens=user.tokens, uid=user.uid)
    user.tokens = tokens
    session.add(user)
    await session.commit()
    return headers.as_response_headers()


@pytest.fixture
async def client(db_session: Any) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator[Any]:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as made:
            yield made
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
async def panel(client: AsyncClient, shop: Shop) -> Panel:
    return Panel(client, shop, await _headers(shop.session, shop.owner.user))


@pytest.fixture
async def insta_panel(client: AsyncClient, insta: Shop, graph: Any) -> Panel:
    return Panel(client, insta, await _headers(insta.session, insta.owner.user))


def _draft(
    data: dict[str, Any] | None = None, *, kind: str = g.MESSAGE, **start: Any
) -> dict[str, Any]:
    """The start and one block, a text unless ``data`` and ``kind`` say
    another."""
    return {
        "nodes": [
            {"id": "start", "kind": g.START, "data": {"words": ["precio"], **start}},
            {"id": "one", "kind": kind, "data": data or {"text": "Desde 100"}},
        ],
        "edges": [{"from": "start", "port": "next", "to": "one"}],
    }


def _menu(*titles: str, text: str = "¿Qué curso?") -> dict[str, Any]:
    """«precio» → a button for each title → «Sale 100»."""
    buttons = [{"id": f"b{i}", "title": title} for i, title in enumerate(titles)]
    draft = _draft({"text": text, "buttons": buttons})
    draft["nodes"].append({"id": "two", "kind": g.MESSAGE, "data": {"text": "Sale 100"}})
    draft["edges"] += [{"from": "one", "port": b["id"], "to": "two"} for b in buttons]
    return draft


# ---------------------------------------------------------------------------
# From drawing it to the customer
# ---------------------------------------------------------------------------
async def test_drawn_published_and_answered(panel, shop, work):
    flow = await panel.draw(_menu("Excel"))
    assert (flow["status"], flow["version"], flow["changed"]) == ("draft", None, True)
    assert flow["to_fix"] == []
    await shop.says("precio")
    assert await shop.runs() == []

    flow = await panel.publish(flow)
    assert (flow["status"], flow["version"], flow["changed"]) == ("active", 1, False)
    await shop.says("precio")
    await work()
    await shop.taps("Excel")
    await work()
    assert shop.texts() == ["¿Qué curso?", "Sale 100"]
    assert await shop.run() == (ENDED, FINISHED)

    # Another who asks and doesn't choose.
    await shop.says("precio", sender="59899111333")
    await work()
    (listed,) = (await panel.ask("GET"))["payload"]
    assert (listed["started"], listed["answered"]) == (2, 1)
    assert "draft" not in listed


async def test_customers_get_what_was_published(panel, shop, work):
    flow = await panel.publish(await panel.draw(_menu("Excel")))
    await shop.says("precio")
    await work()

    changed = await panel.ask("PATCH", f"/{flow['id']}", draft=_menu("Word", text="Elegí"))
    assert (changed["status"], changed["version"], changed["changed"]) == ("active", 1, True)
    await shop.says("precio", sender="59899111333")
    await work()
    assert shop.texts() == ["¿Qué curso?", "¿Qué curso?"]

    published = await panel.publish(flow)
    assert (published["version"], published["changed"]) == (2, False)
    await shop.says("precio", sender="59899111444")
    await work()
    assert shop.texts()[-1] == "Elegí"
    # The first one finishes what they had started.
    await shop.taps("Excel", of=0)
    await work()
    assert shop.texts()[-1] == "Sale 100"


async def test_a_new_one_is_blank_and_in_the_language_of_who_draws_it(panel, shop):
    shop.owner.user.ui_settings = {**(shop.owner.user.ui_settings or {}), "locale": "pt"}
    shop.session.add(shop.owner.user)
    await shop.session.commit()
    flow = await panel.ask("POST", name="  Bienvenida  ")
    assert (flow["name"], flow["inbox_id"], flow["status"]) == ("Bienvenida", None, "draft")
    assert flow["draft"]["locale"] == "pt"
    assert [n["kind"] for n in flow["draft"]["nodes"]] == [g.START]
    assert flow["to_fix"] == [{"node": None, "code": "no_inbox"}]

    # A draft that doesn't say keeps the one it had.
    flow = await panel.ask("PATCH", f"/{flow['id']}", draft=_draft())
    assert flow["draft"]["locale"] == "pt"
    flow = await panel.ask("PATCH", f"/{flow['id']}", draft={**_draft(), "locale": "en"})
    assert flow["draft"]["locale"] == "en"


async def test_what_isnt_sent_stays(panel, shop):
    flow = await panel.draw(_draft())
    renamed = await panel.ask("PATCH", f"/{flow['id']}", name="Otro", draft=None)
    assert renamed["name"] == "Otro"
    assert (renamed["draft"], renamed["inbox_id"]) == (flow["draft"], shop.inbox_id)
    assert (await panel.ask("GET", f"/{flow['id']}"))["name"] == "Otro"


async def test_the_list_says_what_starts_each_one_for_customers(panel, shop):
    flow = await panel.draw(_draft())
    assert flow["start"]["words"] == ["precio"]
    await panel.publish(flow)
    await panel.ask("PATCH", f"/{flow['id']}", draft=_draft(words=["curso"]))
    (listed,) = (await panel.ask("GET"))["payload"]
    assert (listed["start"]["on"], listed["start"]["words"]) == (g.ON_KEYWORD, ["precio"])
    await panel.publish(flow)
    (listed,) = (await panel.ask("GET"))["payload"]
    assert listed["start"]["words"] == ["curso"]


async def test_two_people_drawing_the_same_one(panel, shop):
    flow = await panel.draw(_draft())
    mine = await panel.ask("PATCH", f"/{flow['id']}", draft=_menu("Excel"), tag=flow["tag"])
    assert mine["tag"] != flow["tag"]
    refused = await panel.ask(
        "PATCH", f"/{flow['id']}", 409, name="Otro", draft=_menu("Word"), tag=flow["tag"]
    )
    assert refused["code"] == "changed_elsewhere"
    now = await panel.ask("GET", f"/{flow['id']}")
    assert (now["name"], now["draft"], now["tag"]) == ("Precios", mine["draft"], mine["tag"])
    # The same again, from who didn't get the first answer, isn't another's.
    again = await panel.ask("PATCH", f"/{flow['id']}", draft=_menu("Excel"), tag=flow["tag"])
    assert (again["draft"], again["tag"]) == (mine["draft"], mine["tag"])

    # Who saw the last one goes on, and so does who doesn't say (an API).
    # Publishing it, or another name, isn't another draft.
    renamed = await panel.ask("PATCH", f"/{flow['id']}", name="Otro")
    published = await panel.publish(flow)
    assert renamed["tag"] == published["tag"] == mine["tag"]
    after = await panel.ask("PATCH", f"/{flow['id']}", draft=_menu("Word"), tag=mine["tag"])
    assert after["draft"]["nodes"][1]["data"]["buttons"][0]["title"] == "Word"
    last = await panel.ask("PATCH", f"/{flow['id']}", draft=_draft())

    # Nobody publishes a draft they haven't seen.
    refused = await panel.ask("POST", f"/{flow['id']}/publish", 409, tag=after["tag"])
    assert refused["code"] == "changed_elsewhere"
    now = await panel.ask("GET", f"/{flow['id']}")
    assert (now["version"], now["changed"]) == (published["version"], True)
    now = await panel.ask("POST", f"/{flow['id']}/publish", tag=last["tag"])
    assert (now["version"], now["changed"]) == (published["version"] + 1, False)


async def test_how_much_its_network_takes(panel, insta_panel):
    flow = await panel.draw(_draft())
    assert (flow["network"], flow["limits"]["option_title"]) == (g.WHATSAPP, 24)
    flow = await insta_panel.draw(_draft())
    assert (flow["network"], flow["limits"]["option_title"]) == (g.INSTAGRAM, 20)
    flow = await panel.ask("POST", name="Sin canal")
    assert flow["network"] is None
    assert flow["limits"] == {"notice_room": g.NOTICE_ROOM, "wait": g.WAIT_MAX}


# ---------------------------------------------------------------------------
# What it doesn't take
# ---------------------------------------------------------------------------
async def test_only_administrators_and_only_their_account(panel, shop, db_session):
    flow = await panel.draw(_draft())
    other = await _shop(db_session, "-other")
    theirs = Panel(panel.client, other, await _headers(db_session, other.owner.user))
    assert (await theirs.ask("GET"))["payload"] == []
    await theirs.ask("GET", f"/{flow['id']}", status=404)
    await theirs.ask("POST", f"/{flow['id']}/publish", status=404)
    await theirs.ask("DELETE", f"/{flow['id']}", status=404)
    # Nor an inbox of somebody else.
    await theirs.ask("POST", name="Otro", inbox_id=shop.inbox_id, status=422)

    membership = (
        await db_session.exec(select(AccountUser).where(AccountUser.user_id == shop.owner.user.id))
    ).one()
    membership.role = 0  # An agent now.
    db_session.add(membership)
    await db_session.commit()
    await panel.ask("GET", status=401)
    await panel.ask("POST", name="Otro", status=401)


@pytest.mark.parametrize("name", ["", "   ", None, "a" * 121])
async def test_a_name(panel, name):
    flow = await panel.draw(_draft())
    await panel.ask("PATCH", f"/{flow['id']}", name=name, status=422)


async def test_one_too_big(panel, monkeypatch):
    monkeypatch.setattr(svc, "SIZE_MAX", 1000)
    flow = await panel.draw(_draft())
    await panel.ask("PATCH", f"/{flow['id']}", draft=_draft({"text": "a" * 1000}), status=422)


async def test_a_draft_can_be_half_done_but_not_published(panel):
    flow = await panel.draw({"nodes": [{"id": "start", "kind": g.START}]})
    fix = [{"node": "start", "code": "leads_nowhere"}, {"node": "start", "code": "no_words"}]
    assert flow["to_fix"] == fix
    assert await panel.refused(flow) == fix
    assert (await panel.ask("GET", f"/{flow['id']}"))["status"] == "draft"


async def test_only_an_inbox_that_takes_flows(panel, shop):
    built = await InboxBuilder(
        shop.session,
        InboxBuilderParams(
            account=shop.owner.account, name="Web", channel_type="api", channel_params={}
        ),
    ).perform()
    await shop.session.commit()
    flow = await panel.draw(_draft(), inbox_id=built.inbox.id)
    assert await panel.refused(flow) == [{"node": None, "code": "inbox_not_supported"}]
    # WhatsApp by another provider has no buttons.
    shop.channel.provider = "default"
    shop.session.add(shop.channel)
    await shop.session.commit()
    flow = await panel.draw(_draft())
    assert await panel.refused(flow) == [{"node": None, "code": "inbox_not_supported"}]


async def _codes(panel: Panel, kind: str, **data: Any) -> list[str]:
    return [f["code"] for f in (await panel.draw(_draft(data, kind=kind)))["to_fix"]]


async def test_what_the_account_doesnt_have(panel, shop, ai, db_session):
    other = await _shop(db_session, "-other")
    team, theirs = (
        Team(name="ventas", account_id=shop.account_id),
        Team(name="ventas", account_id=other.account_id),
    )
    db_session.add(team)
    db_session.add(theirs)
    await db_session.commit()
    assert await _codes(panel, g.ACTION, do=g.DO_ASSIGN_TEAM, value=team.id) == []
    assert await _codes(panel, g.ACTION, do=g.DO_ASSIGN_TEAM, value=theirs.id) == ["gone"]
    me, somebody = shop.owner.user.id, other.owner.user.id
    assert await _codes(panel, g.ACTION, do=g.DO_ASSIGN_AGENT, value=me) == []
    assert await _codes(panel, g.ACTION, do=g.DO_ASSIGN_AGENT, value=somebody) == ["gone"]
    # Said once.
    assert await _codes(panel, g.ACTION, do=g.DO_ASSIGN_AGENT) == ["missing_value"]

    assert await _codes(panel, g.ACTION, do=g.DO_HAND_TO_AI) == ["no_ai"]
    await _ai_bot(shop)
    assert await _codes(panel, g.ACTION, do=g.DO_HAND_TO_AI) == []

    assert await _codes(panel, g.CONDITION, test=g.TEST_OPEN) == ["no_hours"]
    shop.inbox.working_hours_enabled = True
    db_session.add(shop.inbox)
    await db_session.commit()
    assert await _codes(panel, g.CONDITION, test=g.TEST_OPEN) == []


@pytest.mark.parametrize(
    ("kind", "data"),
    [(g.ACTION, {"do": g.DO_SET_STAGE}), (g.CONDITION, {"test": g.TEST_STAGE})],
)
async def test_a_stage_somebody_deleted(panel, shop, kind, data):
    first, *rest = stages_of(None)

    async def codes(enabled: bool, stages: Any = None) -> list[str]:
        await save_settings(
            shop.session, account_id=shop.account_id, enabled=enabled, stages=stages
        )
        return await _codes(panel, kind, **data, value=first["key"])

    assert await codes(False) == ["gone"]  # The account doesn't use stages.
    assert await codes(True) == []
    assert await codes(True, rest) == ["gone"]


async def test_only_an_image_uploaded_here(panel, shop):
    ours = object_url(f"accounts/{shop.account_id}/direct_uploads/a/menu.png")
    theirs = object_url(f"accounts/{shop.account_id + 1}/direct_uploads/a/menu.png")
    assert await _codes(panel, g.MESSAGE, image=ours) == []
    assert await _codes(panel, g.MESSAGE, image=theirs) == ["bad_image"]
    assert await _codes(panel, g.MESSAGE, image="https://example.com/a.png") == ["bad_image"]


# ---------------------------------------------------------------------------
# Two that start the same way
# ---------------------------------------------------------------------------
async def test_two_flows_with_the_same_word(panel):
    first = await panel.publish(await panel.draw(_draft(words=["Precio", "Costo"])))
    flow = await panel.draw(_draft(words=["horario", "PRÉCIO"]), name="Horarios")
    clash = {
        "node": "start",
        "code": "taken",
        "flow": {"id": first["id"], "name": "Precios"},
        "word": "PRÉCIO",
    }
    assert flow["to_fix"] == [clash]
    assert await panel.refused(flow) == [clash]
    # The one that is on doesn't get in its own way.
    assert (await panel.ask("GET", f"/{first['id']}"))["to_fix"] == []
    # With the other one off there is room, and then none to turn it on.
    await panel.ask("POST", f"/{first['id']}/pause")
    await panel.publish(flow)
    assert [(f["code"], f["word"]) for f in await panel.refused(first, "resume")] == [
        ("taken", "Precio")
    ]


@pytest.mark.parametrize("on", [g.ON_FIRST_MESSAGE, g.ON_ANY_MESSAGE])
async def test_one_for_the_first_message_and_one_for_any(panel, on):
    first = await panel.publish(await panel.draw(_draft(on=on)))
    second = await panel.draw(_draft(on=on))
    assert second["to_fix"] == [
        {"node": "start", "code": "taken", "flow": {"id": first["id"], "name": "Precios"}}
    ]
    other = g.ON_ANY_MESSAGE if on == g.ON_FIRST_MESSAGE else g.ON_FIRST_MESSAGE
    await panel.publish(await panel.draw(_draft(on=other)))
    await panel.publish(await panel.draw(_draft(on=g.ON_KEYWORD)))


async def test_two_flows_for_the_same_post(insta_panel):
    panel = insta_panel

    async def fix(post: str, *words: str) -> list[str | None]:
        draft = _draft(on=g.ON_COMMENT, post=post, words=list(words))
        found = (await panel.draw(draft))["to_fix"]
        assert all(f["code"] == "taken" for f in found)
        return [f.get("word") for f in found]

    await panel.publish(await panel.draw(_draft(on=g.ON_COMMENT, post="111", words=["info"])))
    assert await fix("111", "Info", "link") == ["Info"]
    assert await fix("111", "link") == []
    assert await fix("111") == []  # For whatever else they write.
    assert await fix("222", "info") == []
    assert await fix(g.POST_ANY, "info") == []  # The one for that post goes first.
    await panel.publish(await panel.draw(_draft(on=g.ON_COMMENT, post="111", words=[])))
    assert await fix("111") == [None]


# ---------------------------------------------------------------------------
# On and off
# ---------------------------------------------------------------------------
async def test_pausing_it_stops_everybody_there(panel, shop, work):
    flow = await panel.publish(await panel.draw(_menu("Excel")))
    await shop.says("precio")
    await work()
    paused = await panel.ask("POST", f"/{flow['id']}/pause")
    assert paused["status"] == "paused"
    assert await shop.run() == (ENDED, STOPPED)
    await shop.says("precio", sender="59899111333")
    await shop.taps("Excel", of=0)
    await work()
    assert len(shop.sent) == 1

    assert (await panel.ask("POST", f"/{flow['id']}/resume"))["status"] == "active"
    # The buttons they already have work again.
    await shop.taps("Excel", of=0)
    await work()
    assert shop.texts() == ["¿Qué curso?", "Sale 100"]


async def test_only_what_makes_sense(panel):
    flow = await panel.draw(_draft())

    async def refuses(what: str) -> str:
        return (await panel.ask("POST", f"/{flow['id']}/{what}", status=422))["code"]

    assert (await refuses("pause"), await refuses("resume")) == ("not_active", "not_paused")
    await panel.publish(flow)
    assert await refuses("resume") == "not_paused"


async def test_changing_its_inbox(panel, shop, db_session):
    built = await InboxBuilder(
        db_session,
        InboxBuilderParams(
            account=shop.owner.account,
            name="Insta",
            channel_type=g.INSTAGRAM,
            channel_params={"instagram_id": "IG-2", "access_token": "tok"},
        ),
    ).perform()
    await db_session.commit()
    flow = await panel.publish(await panel.draw(_draft()))
    path = f"/{flow['id']}"
    await panel.ask("PATCH", path, inbox_id=built.inbox.id, status=422)
    await panel.ask("PATCH", path, inbox_id=shop.inbox_id)  # The same one.
    await panel.ask("POST", path + "/pause")
    moved = await panel.ask("PATCH", path, inbox_id=built.inbox.id)
    assert (moved["inbox_id"], moved["status"]) == (built.inbox.id, "paused")
    # What it had published has to work there too.
    long = _draft({"text": "a" * 1001})
    flow = await panel.publish(await panel.draw(long | {"notice": False}, name="Largo"))
    await panel.ask("POST", f"/{flow['id']}/pause")
    await panel.ask("PATCH", f"/{flow['id']}", inbox_id=built.inbox.id, draft=_draft())
    assert [f["code"] for f in await panel.refused(flow, "resume")] == ["text_too_long"]
    await panel.publish(flow)


async def test_an_inbox_that_is_gone(panel, shop):
    flow = await panel.publish(await panel.draw(_draft()))
    await shop.session.delete(shop.inbox)
    await shop.session.commit()
    flow = await panel.ask("GET", f"/{flow['id']}")
    assert flow["inbox_id"] is None
    assert await panel.refused(flow) == [{"node": None, "code": "no_inbox"}]


async def test_deleting_it(panel, shop, work, db_session):
    flow = await panel.publish(await panel.draw(_menu("Excel")))
    await shop.says("precio")
    await work()
    assert await panel.ask("DELETE", f"/{flow['id']}") == {}
    await panel.ask("GET", f"/{flow['id']}", status=404)
    for model in (Flow, FlowVersion, FlowRun, FlowStep):
        rows = await db_session.exec(select(model).where(model.account_id == shop.account_id))
        assert rows.all() == []
    # Its button is only a text now.
    await shop.taps("Excel")
    await work()
    assert len(shop.sent) == 1


# ---------------------------------------------------------------------------
# Instagram's comments
# ---------------------------------------------------------------------------
async def test_what_waited_for_instagram_doesnt_go_out(insta_panel, insta, graph, delivered):
    draft = _draft(on=g.ON_COMMENT, post=g.POST_ANY, words=[])
    flow = await insta_panel.publish(await insta_panel.draw(draft))
    await _comment(insta, "info")
    await insta_panel.ask("POST", f"/{flow['id']}/pause")
    await _tick(insta)
    assert insta.sent == []

    await insta_panel.ask("POST", f"/{flow['id']}/resume")
    await _comment(insta, "info", who="IGSID-2")
    await insta_panel.ask("DELETE", f"/{flow['id']}")
    await _tick(insta)
    assert insta.sent == []


async def test_publishing_again_keeps_the_next_post(insta_panel, insta, graph, delivered):
    draft = _draft(on=g.ON_COMMENT, post=g.POST_NEXT, words=[])
    flow = await insta_panel.publish(await insta_panel.draw(draft))

    async def post() -> str | None:
        stmt = select(Flow.next_media_id).where(Flow.id == flow["id"])
        return (await insta.session.exec(stmt)).one()

    async def published() -> None:
        """Before what comes after, as Instagram counts whole seconds."""
        version = (
            await insta.session.exec(
                select(FlowVersion)
                .where(FlowVersion.flow_id == flow["id"])
                .order_by(col(FlowVersion.number).desc())
                .limit(1)
            )
        ).one()
        version.created_at = datetime.now(UTC) - timedelta(minutes=10)
        insta.session.add(version)
        await insta.session.commit()

    # Nothing came out yet: it still waits, from the first time.
    graph.published = {"100": datetime.now(UTC) - timedelta(hours=1)}
    await published()
    await insta_panel.publish(flow)
    assert await post() is None
    # It came out, and nobody commented it when the text was corrected.
    await published()
    graph.published["200"] = datetime.now(UTC) - timedelta(minutes=5)
    corrected = {**draft, "nodes": [*_draft()["nodes"]]}
    corrected["nodes"][0] = draft["nodes"][0]
    await insta_panel.publish(flow, draft=corrected)
    assert await post() == "200"
    # Known already: nobody asks again.
    graph.published = {}
    await insta_panel.publish(flow)
    assert await post() == "200"
    # For any, and then for the next one again: another.
    await insta_panel.publish(flow, draft=_draft(on=g.ON_COMMENT, post=g.POST_ANY, words=[]))
    assert await post() is None
    await insta_panel.publish(flow, draft=draft)
    assert await post() is None


async def test_the_queue_goes_with_the_flow(insta_panel, insta, graph, delivered):
    draft = _draft(on=g.ON_COMMENT, post=g.POST_ANY, words=[])
    flow = await insta_panel.publish(await insta_panel.draw(draft))
    await _comment(insta, "info")
    await insta_panel.ask("DELETE", f"/{flow['id']}")
    rows = await insta.session.exec(
        select(InstagramCommentSend).where(InstagramCommentSend.account_id == insta.account_id)
    )
    assert rows.all() == []
