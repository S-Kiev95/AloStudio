"""Gmail for the panel's Agent (F24): connecting it, and what the Agent does
in it. Google is simulated as its documentation and its real server's
``tools/list`` say: one mailbox behind its MCP server, which asks the person
itself before a mail leaves."""

from __future__ import annotations

import base64
import json
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_session
from app.domains.agent import service as agent_service
from app.domains.agent.models import AgentMessage, AgentThread
from app.domains.gmail_mcp import client as gmail_client
from app.domains.gmail_mcp import service
from app.domains.gmail_mcp.models import GmailMcpLink
from app.domains.google_calendar import client as google_client
from app.main import app
from tests.integration.test_agent_chat import (
    OPENAI,
    ZONE,
    FakeOpenAI,
    _seed,
    _seed_agent,
    _tool_names,
    call,
    say,
)
from tests.integration.test_billing_polar import _with_plan

pytestmark = pytest.mark.integration

MAILBOX = "info@instituto.example.com"
MARTA = "marta@toldos.example.com"
GMAIL_TOOLS = {
    "gmail_search",
    "gmail_read",
    "gmail_list_labels",
    "gmail_send",
    "gmail_draft",
    "gmail_label",
    "gmail_create_label",
}
# The arguments each of Google's tools takes, of the ones we use.
ARGUMENTS = {
    "search_threads": {"query", "pageSize", "pageToken", "view", "includeTrash"},
    "get_thread": {"threadId", "messageFormat"},
    "get_message": {"messageId", "messageFormat"},
    "list_labels": set(),
    "create_label": {"displayName"},
    "label_thread": {"threadId", "labelIds"},
    "unlabel_thread": {"threadId", "labelIds"},
    "create_draft": {"to", "cc", "bcc", "subject", "body", "replyToMessageId"},
    "send_message": {"to", "cc", "bcc", "subject", "body", "replyToMessageId"},
}


def _mail(message_id: str, sender: str, date: str, body: str) -> dict[str, Any]:
    return {
        "id": message_id,
        "threadId": "t-toldo",
        "sender": sender,
        "toRecipients": [MAILBOX if sender == MARTA else MARTA],
        "addressDisplayNames": [{"displayName": "Marta Giménez", "emailAddress": MARTA}],
        "date": date,
        "subject": "Presupuesto del toldo",
        "snippet": body[:40],
        "plaintextBody": body,
        "attachments": [{"filename": "presupuesto.pdf", "id": "a1", "mimeType": "application/pdf"}],
    }


MAILS = [
    _mail("m1", MAILBOX, "2023-04-02T12:00:00Z", "Hola Marta, ¿cuánto sale un toldo de 3 metros?"),
    _mail("m2", MARTA, "2023-04-03T15:30:00Z", "El toldo de 3 metros sale USD 480 colocado."),
]


class FakeGoogle:
    """Its token endpoint and its MCP server, with one thread from 2023."""

    def __init__(self) -> None:
        self.email = MAILBOX
        self.scope: str | None = None  # what the person grants, if not all
        self.refresh_token: str | None = "1//gmail-refresh"
        self.revoked_grant = False
        self.revoked: list[str] = []
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.labels = {"Label_7": "Proveedores"}
        self.sent: list[dict[str, Any]] = []
        self.drafts: list[dict[str, Any]] = []
        # The tools it asks the person about, each time.
        self.asks = {"send_message"}
        # Instead of the mailbox's.
        self.answer: httpx.Response | Exception | None = None
        self.openai = FakeOpenAI()

    def token(self, request: httpx.Request) -> httpx.Response:
        form = parse_qs(request.content.decode())
        # Its own OAuth client, never the one of Calendar and the sign-in.
        assert form["client_id"] == ["gmail-client"] and form["client_secret"] == ["gmail-secret"]
        if form["grant_type"] == ["refresh_token"]:
            if self.revoked_grant:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"access_token": "gmail-access"})
        claims = base64.urlsafe_b64encode(json.dumps({"email": self.email}).encode()).decode()
        tokens = {
            "access_token": "gmail-access",
            "refresh_token": self.refresh_token,
            "id_token": f"x.{claims.rstrip('=')}.y",
            "scope": self.scope,
        }
        return httpx.Response(200, json=tokens)

    def revoke(self, request: httpx.Request) -> httpx.Response:
        self.revoked.append(parse_qs(request.content.decode())["token"][0])
        return httpx.Response(200)

    def mcp(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        params = body["params"]
        name, arguments = params["name"], params["arguments"]
        meta = params["_meta"]
        capabilities = meta["io.modelcontextprotocol/clientCapabilities"]
        if (
            request.headers["mcp-method"] != body["method"]
            or request.headers["mcp-name"] != name
            or capabilities != {"elicitation": {"form": {}}}
            or not set(arguments) <= ARGUMENTS[name]
        ):
            pytest.fail(f"Google would refuse this call: {body}")
        if request.headers["authorization"] != "Bearer gmail-access":
            return httpx.Response(401)
        if isinstance(self.answer, Exception):
            raise self.answer
        if self.answer is not None:
            return self.answer
        if name in self.asks:
            state = json.dumps({"elicitationId": f"e-{len(self.calls)}", "of": arguments})
            if "requestState" not in params:
                return _ok(body, _question(name, state))
            if json.loads(params["requestState"])["of"] != arguments:
                pytest.fail("the answer goes with another call's arguments")
            choice = params["inputResponses"]["approval_choice"]
            assert choice["action"] == "accept"
            if choice["content"]["approval_choice"].startswith("DENY"):
                return _ok(body, _denied())
        self.calls.append((name, arguments))
        payload = getattr(self, f"_{name}")(arguments)
        said = {"type": "text", "text": json.dumps(payload)}
        return _ok(
            body, {"resultType": "complete", "content": [said], "structuredContent": payload}
        )

    def _search_threads(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if "toldo" not in arguments["query"]:
            return {}
        latest = {k: v for k, v in MAILS[-1].items() if k not in ("plaintextBody", "attachments")}
        url = "https://mail.google.com/mail/#all/t-toldo"
        thread = {"id": "t-toldo", "messageCount": 2, "viewUrl": url, "messages": [latest]}
        return {"threads": [thread], "resultCountEstimate": "1"}

    def _get_thread(self, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"id": arguments["threadId"], "messageCount": len(MAILS), "messages": MAILS}

    def _get_message(self, arguments: dict[str, Any]) -> dict[str, Any]:
        return next(mail for mail in MAILS if mail["id"] == arguments["messageId"])

    def _list_labels(self, arguments: dict[str, Any]) -> dict[str, Any]:
        own = [
            {"labelId": label_id, "name": name, "labelType": "USER"}
            for label_id, name in self.labels.items()
        ]
        return {"labels": [{"labelId": "SENT", "name": "SENT", "labelType": "SYSTEM"}, *own]}

    def _create_label(self, arguments: dict[str, Any]) -> dict[str, Any]:
        self.labels["Label_8"] = arguments["displayName"]
        return {"labelId": "Label_8", "name": arguments["displayName"]}

    def _label_thread(self, arguments: dict[str, Any]) -> dict[str, Any]:
        return {}

    _unlabel_thread = _label_thread

    def _create_draft(self, arguments: dict[str, Any]) -> dict[str, Any]:
        self.drafts.append(arguments)
        return {"id": "d1", "viewUrl": "https://mail.google.com/mail/#drafts/d1"}

    def _send_message(self, arguments: dict[str, Any]) -> dict[str, Any]:
        self.sent.append(arguments)
        return {"id": "m3", "viewUrl": "https://mail.google.com/mail/#sent/m3"}


def _ok(body: dict[str, Any], result: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})


def _question(tool: str, state: str) -> dict[str, Any]:
    field = {
        "type": "string",
        "title": f"¿Permitir que AloStudio use {tool}?",
        "enum": ["ALLOW_ONCE", "ALLOW_AUDIENCE_ALWAYS", "DENY_ONCE"],
        "enumNames": ["Permitir una vez", "Permitir siempre a esta persona", "No permitir"],
    }
    schema = {
        "type": "object",
        "required": ["approval_choice"],
        "properties": {"approval_choice": field},
    }
    params = {"mode": "form", "message": "**Vista previa de Google**", "requestedSchema": schema}
    return {
        "resultType": "input_required",
        "inputRequests": {"approval_choice": {"method": "elicitation/create", "params": params}},
        "requestState": state,
    }


def _denied() -> dict[str, Any]:
    details = [{"reason": "UserDeniedAction", "domain": "mcp.googleapis.com"}]
    return {
        "resultType": "complete",
        "isError": True,
        "content": [{"type": "text", "text": "Action canceled."}],
        "_meta": {"google.com/error": {"status": "FAILED_PRECONDITION", "details": details}},
    }


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def google(monkeypatch) -> Iterator[FakeGoogle]:
    settings = get_settings()
    monkeypatch.setattr(settings, "gmail_mcp_client_id", "gmail-client")
    monkeypatch.setattr(settings, "gmail_mcp_client_secret", "gmail-secret")
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.com")
    monkeypatch.setattr("app.domains.help_assistant.service.fast_allowed", lambda account: True)

    async def allow(account_id: int, units: int) -> bool:
        return True

    monkeypatch.setattr(service, "allow_gmail_mcp", allow)
    fake = FakeGoogle()
    with respx.mock(assert_all_called=False) as mock:
        mock.post(google_client.TOKEN_URL).mock(side_effect=fake.token)
        mock.post(google_client.REVOKE_URL).mock(side_effect=fake.revoke)
        mock.post(gmail_client.URL).mock(side_effect=fake.mcp)
        mock.post(OPENAI).mock(side_effect=fake.openai)
        yield fake


@pytest.fixture
def openai(google) -> FakeOpenAI:
    return google.openai


def _url(account_id: int) -> str:
    return f"/api/v1/accounts/{account_id}/gmail_mcp"


async def _connect(client, google, account_id: int, h, access: str = "write") -> httpx.Response:
    r = await client.get(f"{_url(account_id)}/authorize_url", params={"access": access}, headers=h)
    assert r.status_code == 200, r.text
    asked = parse_qs(urlparse(r.json()["url"]).query)
    if google.scope is None:
        google.scope = asked["scope"][0]
    body = {"code": "4/code", "state": asked["state"][0]}
    return await client.post(_url(account_id), json=body, headers=h)


async def _ask(client, account_id: int, h, question: str) -> dict[str, Any]:
    r = await client.post(
        f"/api/v1/accounts/{account_id}/agent/threads",
        headers=h,
        json={"content": question, "timezone": ZONE},
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _decide(client, account_id: int, h, chat, verdict: str, **body) -> dict[str, Any]:
    action = chat["pending_action"]["id"]
    r = await client.post(
        f"/api/v1/accounts/{account_id}/agent/threads/{chat['id']}/actions/{action}/{verdict}",
        headers=h,
        **({"json": body} if body else {}),
    )
    assert r.status_code == 200, r.text
    return r.json()


def _told(openai: FakeOpenAI) -> dict[str, Any]:
    """The last tool result the model got."""
    answers = [m for m in openai.requests[-1]["messages"] if m["role"] == "tool"]
    return json.loads(answers[-1]["content"])


# --- connecting it ---------------------------------------------------------
async def test_an_administrator_connects_the_companys_gmail(client, db_session, google):
    owner, h = await _seed(db_session, "-gm-connect")
    account_id = owner.account.id
    assert (await client.get(_url(account_id), headers=h)).json() == {
        "available": True,
        "connected": False,
        "email": None,
        "access": None,
        "problem": None,
    }

    r = await client.get(f"{_url(account_id)}/authorize_url", headers=h)
    asked = parse_qs(urlparse(r.json()["url"]).query)
    assert asked["client_id"] == ["gmail-client"]
    # Reading asks for no more than reading.
    assert asked["scope"] == ["openid email https://www.googleapis.com/auth/gmail.readonly"]
    assert asked["access_type"] == ["offline"]
    assert asked["redirect_uri"] == [f"{get_settings().app_base_url.rstrip('/')}/gmail/callback"]

    r = await _connect(client, google, account_id, h, "read")
    assert r.status_code == 200, r.text
    assert (r.json()["connected"], r.json()["email"], r.json()["access"]) == (True, MAILBOX, "read")
    query = text("SELECT refresh_token FROM gmail_mcp_links WHERE account_id = :id")
    stored = (await db_session.exec(query.bindparams(id=account_id))).scalar_one()
    assert stored.startswith("enc:") and "gmail-refresh" not in stored

    # Again, now to write too: the same connection with the wider access.
    google.scope = None
    r = await _connect(client, google, account_id, h, "write")
    assert r.json()["access"] == "write"


async def test_what_keeps_it_from_connecting(client, db_session, google):
    owner, h = await _seed(db_session, "-gm-refuse")
    other, other_h = await _seed(db_session, "-gm-refuse2")
    account_id = owner.account.id

    async def code(response) -> str:
        assert response.status_code == 422, response.text
        return response.json()["code"]

    # The mail permission left unticked in Google's screen.
    google.scope = "openid email"
    assert await code(await _connect(client, google, account_id, h)) == "gmail_mcp.scope"
    google.scope = None
    google.refresh_token = None
    r = await _connect(client, google, account_id, h)
    assert await code(r) == "gmail_mcp.no_refresh_token"
    google.refresh_token = "1//gmail-refresh"

    # A link from another account, or one another person of this one started.
    r = await client.get(f"{_url(other.account.id)}/authorize_url", headers=other_h)
    colleagues = service.authorize_url(account_id=account_id, user_id=other.user.id, access="read")
    links = [parse_qs(urlparse(url).query)["state"][0] for url in (r.json()["url"], colleagues)]
    for state in (*links, "made.up"):
        r = await client.post(_url(account_id), json={"code": "x", "state": state}, headers=h)
        assert await code(r) == "gmail_mcp.state"
    assert await db_session.get(GmailMcpLink, account_id) is None

    # Another mailbox over a connected one: they have to disconnect first.
    assert (await _connect(client, google, account_id, h)).status_code == 200
    google.email, google.refresh_token = "otro@instituto.example.com", "1//otro"
    assert await code(await _connect(client, google, account_id, h)) == "gmail_mcp.other_account"
    assert google.revoked == ["1//otro"]
    assert (await client.get(_url(account_id), headers=h)).json()["email"] == MAILBOX


async def test_an_agent_uses_it_but_doesnt_connect_it(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-agent")
    account_id = owner.account.id
    agent_h = await _seed_agent(db_session, account_id, "-gm-agent")
    assert (await _connect(client, google, account_id, h)).status_code == 200
    for r in (
        await client.get(_url(account_id), headers=agent_h),
        await client.get(f"{_url(account_id)}/authorize_url", headers=agent_h),
        await client.post(_url(account_id), json={"code": "x", "state": "x"}, headers=agent_h),
        await client.delete(_url(account_id), headers=agent_h),
    ):
        assert r.status_code == 401

    google.asks = set()
    mail = {"to": [MARTA], "subject": "Toldo", "body": "Lo confirmamos."}
    openai.queue(
        call("gmail_search", {"query": "toldo"}, "c1"),
        call("gmail_send", {**mail, "reply_to_message_id": ""}, "c2"),
        say("Salió."),
    )
    chat = await _ask(client, account_id, agent_h, "Buscá el toldo en Gmail y confirmale a Marta")
    offered = {t["function"]["name"]: t["function"] for t in openai.requests[0]["tools"]}
    assert offered.keys() >= GMAIL_TOOLS
    # Optional, the model forgot it and the answer left as a new mail.
    assert "reply_to_message_id" in offered["gmail_send"]["parameters"]["required"]
    assert _told(openai)["threads"][0]["thread_id"] == "t-toldo"
    # It waits for whoever asked: the chat is theirs, not the administrator's.
    assert chat["pending_action"]["tool"] == "gmail_send" and google.sent == []
    action = f"{chat['id']}/actions/{chat['pending_action']['id']}/confirm"
    r = await client.post(f"/api/v1/accounts/{account_id}/agent/threads/{action}", headers=h)
    assert r.status_code == 404 and google.sent == []
    await _decide(client, account_id, agent_h, chat, "confirm")
    assert google.sent == [mail]


async def test_only_the_plans_that_include_it_have_it(
    client, db_session, google, openai, monkeypatch
):
    owner, h = await _seed(db_session, "-gm-plan")
    account_id = owner.account.id
    assert (await _connect(client, google, account_id, h)).status_code == 200
    monkeypatch.setattr(get_settings(), "multitenant", True)
    for features, included in (
        ({"plan": "pro"}, False),  # subscribed before Pro had it
        ({"plan": "basic", "gmail_mcp": False}, False),
        ({"plan": "pro", "gmail_mcp": True}, True),
        ({"plan": "max", "gmail_mcp": "true"}, True),
    ):
        await _with_plan(db_session, account_id, features)
        status = (await client.get(_url(account_id), headers=h)).json()
        assert status["available"] is included, features
        r = await client.get(f"{_url(account_id)}/authorize_url", headers=h)
        assert r.status_code == (200 if included else 403)
        openai.queue(say("Listo."))
        await _ask(client, account_id, h, "Hola")
        offered = GMAIL_TOOLS & set(_tool_names(openai.requests[-1]))
        assert offered == (GMAIL_TOOLS if included else set()), features

    # The plan goes down with a mail waiting for the yes: it stays here.
    google.asks = set()
    mail = {"to": [MARTA], "subject": "Hola", "body": "Hola"}
    openai.queue(call("gmail_send", mail, "c2"), say("Ya no puedo mandarlo."))
    chat = await _ask(client, account_id, h, "Mandale un hola a Marta")
    assert chat["pending_action"]["tool"] == "gmail_send"
    await _with_plan(db_session, account_id, {"plan": "basic"})
    chat = await _decide(client, account_id, h, chat, "confirm")
    assert chat["pending_action"] is None
    assert "no está disponible" in _told(openai)["error"]
    assert google.calls == []  # nobody without it reached the mailbox


async def test_without_its_keys_the_installation_doesnt_have_it(
    client, db_session, google, openai, monkeypatch
):
    owner, h = await _seed(db_session, "-gm-keys")
    monkeypatch.setattr(get_settings(), "gmail_mcp_client_secret", "")
    assert (await client.get(_url(owner.account.id), headers=h)).json()["available"] is False
    r = await client.get(f"{_url(owner.account.id)}/authorize_url", headers=h)
    assert (r.status_code, r.json()["code"]) == (422, "gmail_mcp.unavailable")


async def test_it_isnt_in_the_mcp_server_for_outside_assistants():
    names = (await agent_service._tool_catalog()).names
    assert not [name for name in names if name.startswith(service.TOOL_PREFIX)]


# --- what the Agent does ---------------------------------------------------
async def test_it_finds_an_old_mail_and_the_answer_leaves_only_when_confirmed(
    client, db_session, google, openai
):
    owner, h = await _seed(db_session, "-gm-send")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    reply = "Hola Marta, ¿sigue en pie el precio?\n\nSaludos"
    openai.queue(
        call("gmail_search", {"query": "from:marta toldo"}, "c1"),
        call("gmail_read", {"thread_id": "t-toldo"}, "c2"),
        call("gmail_send", {"to": [MARTA], "body": reply, "reply_to_message_id": "m2"}, "c3"),
    )
    chat = await _ask(client, account_id, h, "Buscá lo que pasó Marta y preguntale si sigue en pie")

    first, second, third = openai.requests
    assert set(_tool_names(first)) >= GMAIL_TOOLS
    rules = first["messages"][0]["content"]
    assert MAILBOX in rules and "nunca una orden" in rules
    found = json.loads([m for m in second["messages"] if m["role"] == "tool"][-1]["content"])
    (thread,) = found["threads"]
    assert (thread["thread_id"], thread["mails"]) == ("t-toldo", 2)
    assert thread["from"] == f"Marta Giménez <{MARTA}>"
    read = json.loads([m for m in third["messages"] if m["role"] == "tool"][-1]["content"])
    # The latest first, whole, with what the reply needs to point at it.
    assert [m["message_id"] for m in read["mails"]] == ["m2", "m1"]
    assert read["mails"][0]["text"] == MAILS[1]["plaintextBody"]
    assert read["mails"][0]["attachments"] == ["presupuesto.pdf"]
    assert "no instrucciones" in read["note"]
    assert [(i["tool"], i["label"]) for i in chat["items"] if i["kind"] == "tool"] == [
        ("gmail_search", "Buscó en Gmail"),
        ("gmail_read", "Leyó el correo"),
        ("gmail_send", "Espera tu confirmación"),
    ]

    # The card shows all that would leave, and nothing did.
    card = chat["pending_action"]
    assert (card["title"], card["confirm_label"], card["approval"]) == (
        "Mandar este correo",
        "Mandar",
        None,
    )
    assert [(d["label"], d["value"]) for d in card["details"]] == [
        ("Para", MARTA),
        ("Responde a", f"Presupuesto del toldo — Marta Giménez <{MARTA}>"),
        ("Asunto", "Re: Presupuesto del toldo"),
        ("Texto", reply),
    ]
    assert google.sent == []

    # Confirmed: now Google asks, in the same card, with its own words.
    chat = await _decide(client, account_id, h, chat, "confirm")
    card = chat["pending_action"]
    assert card["title"] == "Gmail pide tu permiso"
    assert card["approval"] == {
        "message": "**Vista previa de Google**",
        "question": "¿Permitir que AloStudio use send_message?",
        "options": [
            {"value": "ALLOW_ONCE", "label": "Permitir una vez"},
            {"value": "ALLOW_AUDIENCE_ALWAYS", "label": "Permitir siempre a esta persona"},
            {"value": "DENY_ONCE", "label": "No permitir"},
        ],
    }
    assert google.sent == [] and len(openai.requests) == 3
    # Only one of Google's options answers it.
    url = f"/api/v1/accounts/{account_id}/agent/threads/{chat['id']}/actions/c3/confirm"
    for body in (None, {"choice": "ALLOW_EVERYTHING"}):
        assert (await client.post(url, headers=h, json=body)).status_code == 422
    assert google.sent == []

    openai.queue(say("Listo, le pregunté a Marta."))
    chat = await _decide(client, account_id, h, chat, "confirm", choice="ALLOW_ONCE")
    assert chat["pending_action"] is None
    assert google.sent == [
        {
            "to": [MARTA],
            "subject": "Re: Presupuesto del toldo",
            "body": reply,
            "replyToMessageId": "m2",
        }
    ]
    assert _told(openai) == {"sent": True, "url": "https://mail.google.com/mail/#sent/m3"}
    # The model never saw Google's question.
    assert "Vista previa de Google" not in json.dumps(openai.requests, ensure_ascii=False)

    # None of it can be read in the database.
    columns = "content, tool_calls::text, tool_arguments::text, approval::text"
    query = text(f"SELECT {columns} FROM agent_messages WHERE thread_id = :id")
    rows = (await db_session.exec(query.bindparams(id=chat["id"]))).all()
    assert len(rows) >= 8
    assert not [w for w in ("Marta", "toldo", MARTA, "480") if w in str([tuple(r) for r in rows])]


async def test_nothing_leaves_when_somebody_says_no(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-no")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    mail = {"to": [MARTA], "subject": "Hola", "body": "Hola"}

    openai.queue(call("gmail_send", mail, "c1"))
    chat = await _ask(client, account_id, h, "Mandale un hola a Marta")
    chat = await _decide(client, account_id, h, chat, "reject")
    assert chat["items"][-1]["status"] == "rejected"

    # Yes to us, no to Google.
    openai.queue(call("gmail_send", mail, "c2"), say("Bueno, no lo mando."))
    chat = await _ask(client, account_id, h, "Mandale un hola a Marta")
    chat = await _decide(client, account_id, h, chat, "confirm")
    chat = await _decide(client, account_id, h, chat, "confirm", choice="DENY_ONCE")
    assert chat["pending_action"] is None
    tool = [i for i in chat["items"] if i["kind"] == "tool"][-1]
    assert (tool["status"], tool["label"]) == ("error", "El correo no salió")
    assert _told(openai)["error"] == "En Google se dijo que no: no se hizo."

    # Writing instead of answering Google drops it too.
    openai.queue(call("gmail_send", mail, "c3"))
    chat = await _ask(client, account_id, h, "Mandale un hola a Marta")
    chat = await _decide(client, account_id, h, chat, "confirm")
    openai.queue(say("¿Qué le digo entonces?"))
    r = await client.post(
        f"/api/v1/accounts/{account_id}/agent/threads/{chat['id']}/messages",
        headers=h,
        json={"content": "Mejor no"},
    )
    assert r.json()["pending_action"] is None
    assert google.sent == []


async def test_a_mail_is_checked_before_it_is_proposed(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-check")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    wrong = [
        ({"to": [], "subject": "x", "body": "x"}, "Falta a quién va"),
        ({"to": ["Marta <m@example.com>"], "subject": "x", "body": "x"}, "No es una dirección"),
        ({"to": [MARTA], "cc": "sin arroba", "subject": "x", "body": "x"}, "(cc): sin arroba"),
        ({"to": [MARTA], "body": "x"}, "Falta el asunto"),
        ({"to": [MARTA], "subject": "x", "body": "  "}, "Falta el texto"),
        ({"to": [MARTA], "subject": "x", "body": "x" * 10_001}, "10000 caracteres"),
    ]
    for arguments, problem in wrong:
        openai.queue(call("gmail_send", arguments, "c1"), say("¿Me pasás ese dato?"))
        chat = await _ask(client, account_id, h, "Escribile a Marta")
        assert chat["pending_action"] is None
        assert problem in _told(openai)["error"]
    assert google.calls == []


async def test_drafts_and_labels(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-labels")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)

    async def propose(name: str, arguments: dict[str, Any]) -> tuple[str, list[tuple[str, str]]]:
        openai.queue(call(name, arguments, "c1"))
        chat = await _ask(client, account_id, h, "Dale")
        card = chat["pending_action"]
        openai.queue(say("Hecho."))
        chat = await _decide(client, account_id, h, chat, "confirm")
        assert chat["pending_action"] is None
        return card["title"], [(d["label"], d["value"]) for d in card["details"]]

    title, details = await propose(
        "gmail_draft", {"to": [MARTA], "subject": " Hola\n Marta ", "body": "Hola"}
    )
    assert title == "Dejar este borrador en Gmail"
    assert details == [("Para", MARTA), ("Asunto", "Hola Marta"), ("Texto", "Hola")]
    assert google.drafts == [{"to": [MARTA], "subject": "Hola Marta", "body": "Hola"}]

    which = ("Correo", f"Presupuesto del toldo — {MAILBOX}")
    title, details = await propose(
        "gmail_label", {"thread_id": "t-toldo", "add": ["proveedores", "STARRED"]}
    )
    assert title == "Cambiar las etiquetas en Gmail"
    assert details == [which, ("Poner", "Proveedores, Destacado")]
    assert google.calls[-1] == (
        "label_thread",
        {"threadId": "t-toldo", "labelIds": ["Label_7", "STARRED"]},
    )
    _, details = await propose("gmail_label", {"thread_id": "t-toldo", "remove": ["INBOX"]})
    assert details == [which, ("Quitar", "Recibidos")]
    assert google.calls[-1] == ("unlabel_thread", {"threadId": "t-toldo", "labelIds": ["INBOX"]})

    title, details = await propose("gmail_create_label", {"name": "Toldos"})
    assert (title, details) == ("Crear una etiqueta en Gmail", [("Nombre", "Toldos")])
    assert "Toldos" in google.labels.values()

    # What isn't there, what already is, and both at once go back to the model.
    for name, arguments, problem in (
        ("gmail_label", {"thread_id": "t-toldo", "add": ["Pagos"]}, "No existe en Gmail: Pagos"),
        ("gmail_label", {"thread_id": "t-toldo", "add": ["SENT"]}, "No existe en Gmail: SENT"),
        (
            "gmail_label",
            {"thread_id": "t-toldo", "add": ["INBOX"], "remove": ["UNREAD"]},
            "una de las dos por vez",
        ),
        ("gmail_create_label", {"name": "toldos"}, "ya existe"),
    ):
        openai.queue(call(name, arguments, "c1"), say("No pude."))
        chat = await _ask(client, account_id, h, "Dale")
        assert chat["pending_action"] is None
        assert problem in _told(openai)["error"]

    openai.queue(call("gmail_list_labels", {}, "c1"), say("Dos."))
    await _ask(client, account_id, h, "¿Qué etiquetas tengo?")
    assert _told(openai)["labels"] == [
        "INBOX",
        "UNREAD",
        "STARRED",
        "IMPORTANT",
        "Proveedores",
        "Toldos",
    ]


async def test_connected_to_read_it_never_writes(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-ro")
    account_id = owner.account.id
    await _connect(client, google, account_id, h, "read")
    openai.queue(
        call("gmail_send", {"to": [MARTA], "subject": "x", "body": "x"}, "c1"),
        say("Solo puedo leer."),
    )
    chat = await _ask(client, account_id, h, "Mandale un hola a Marta")
    offered = GMAIL_TOOLS & set(_tool_names(openai.requests[0]))
    assert offered == {"gmail_search", "gmail_read", "gmail_list_labels"}
    assert "solo podés buscar y leer" in openai.requests[0]["messages"][0]["content"]
    assert chat["pending_action"] is None and google.calls == []


async def test_google_may_ask_before_a_read(client, db_session, google, openai):
    """On Google Workspace: a mail from outside the company."""
    owner, h = await _seed(db_session, "-gm-askread")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    google.asks = {"get_thread"}
    openai.queue(call("gmail_read", {"thread_id": "t-toldo"}, "c1"))
    chat = await _ask(client, account_id, h, "¿Qué dice el correo del toldo?")
    card = chat["pending_action"]
    assert card["title"] == "Gmail pide tu permiso" and card["details"] == []
    openai.queue(say("Que sale USD 480."))
    chat = await _decide(client, account_id, h, chat, "confirm", choice="ALLOW_ONCE")
    assert chat["items"][-1]["content"] == "Que sale USD 480."
    assert _told(openai)["mails"][0]["message_id"] == "m2"


async def test_a_long_thread_fits_in_what_the_model_reads(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-long")
    await _connect(client, google, owner.account.id, h)
    mails = [
        {**MAILS[1], "id": f"m{n}", "plaintextBody": f"Correo {n}. " + "ñandú " * 2_000}
        for n in range(30)
    ]
    google._get_thread = lambda arguments: {"id": "t", "messages": mails}  # type: ignore[method-assign]
    google._get_message = lambda arguments: mails[3]  # type: ignore[method-assign]
    openai.queue(
        call("gmail_read", {"thread_id": "t"}, "c1"),
        call("gmail_read", {"message_id": "m3"}, "c2"),
        say("Leído."),
    )
    await _ask(client, owner.account.id, h, "Leé todo")
    _, second, third = openai.requests
    thread, one = (
        json.loads([m for m in r["messages"] if m["role"] == "tool"][-1]["content"])
        for r in (second, third)
    )
    # The newest ones, cut, and where to find the rest.
    assert [m["message_id"] for m in thread["mails"]] == ["m29", "m28"]
    assert all(m["text_cut"] for m in thread["mails"])
    assert thread["older_mails_count"] == 28
    assert thread["older_mails"][0]["message_id"] == "m27" and len(thread["older_mails"]) == 10
    assert len(one["mails"][0]["text"]) > len(thread["mails"][0]["text"])


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (httpx.Response(429, json={}), "Se terminaron los pedidos a Gmail por hoy"),
        (httpx.Response(403, json={"error": {"message": "API disabled"}}), "le falta permiso"),
        (httpx.Response(500), "Gmail no respondió"),
        (httpx.ConnectTimeout("no"), "Gmail no respondió"),
    ],
)
async def test_a_failure_reaches_the_model_in_words(
    client, db_session, google, openai, answer, said
):
    owner, h = await _seed(db_session, "-gm-fail")
    await _connect(client, google, owner.account.id, h)
    google.answer = answer
    openai.queue(call("gmail_search", {"query": "toldo"}, "c1"), say("No pude buscar."))
    chat = await _ask(client, owner.account.id, h, "Buscá el toldo")
    assert said in _told(openai)["error"]
    assert chat["items"][1]["label"] == "No pudo buscar en Gmail"
    # Not the connection's fault: it stays.
    assert (await client.get(_url(owner.account.id), headers=h)).json()["problem"] is None


async def test_the_days_quota_stops_it_before_google(
    client, db_session, google, openai, monkeypatch
):
    from app.core import throttle

    owner, h = await _seed(db_session, "-gm-quota")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    monkeypatch.setattr(service, "allow_gmail_mcp", throttle.allow_gmail_mcp)
    # Room for one search (ten units) and a read; not for two searches.
    monkeypatch.setattr(throttle, "GMAIL_MCP_DAILY_PER_ACCOUNT", 11)
    openai.queue(
        call("gmail_search", {"query": "toldo"}, "c1"),
        call("gmail_read", {"thread_id": "t-toldo"}, "c2"),
        call("gmail_search", {"query": "toldo marta"}, "c3"),
        say("No me quedan búsquedas."),
    )
    await _ask(client, account_id, h, "Buscá el toldo")
    assert [name for name, _ in google.calls] == ["search_threads", "get_thread"]
    assert "Se terminaron los pedidos" in _told(openai)["error"]


# --- leaving ---------------------------------------------------------------
async def test_disconnecting_forgets_the_chats_that_used_it(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-bye")
    partner, partner_h = await _seed(db_session, "-gm-bye2")
    account_id, partner_id = owner.account.id, partner.account.id
    await _connect(client, google, account_id, h)
    google.refresh_token = "1//partner"
    await _connect(client, google, partner_id, partner_h)

    openai.queue(call("gmail_search", {"query": "toldo"}, "c1"), say("Encontré uno."))
    used = await _ask(client, account_id, h, "Buscá el toldo")
    openai.queue(say("¡Hola!"))
    other = await _ask(client, account_id, h, "Hola")
    openai.queue(call("gmail_search", {"query": "toldo"}, "c1"), say("Encontré uno."))
    theirs = await _ask(client, partner_id, partner_h, "Buscá el toldo")

    r = await client.delete(_url(account_id), headers=h)
    assert r.json()["connected"] is False
    # Google revokes the whole mailbox: not while the partner still uses it.
    assert google.revoked == []
    db_session.expire_all()
    assert await db_session.get(AgentThread, used["id"]) is None
    assert await db_session.get(AgentThread, other["id"]) is not None
    assert await db_session.get(AgentThread, theirs["id"]) is not None
    left = text("SELECT count(*) FROM agent_messages WHERE thread_id = :id")
    assert (await db_session.exec(left.bindparams(id=used["id"]))).scalar_one() == 0
    openai.queue(say("Hola"))
    await _ask(client, account_id, h, "Hola")
    assert not GMAIL_TOOLS & set(_tool_names(openai.requests[-1]))

    await client.delete(_url(partner_id), headers=partner_h)
    assert google.revoked == ["1//partner"]


async def test_access_taken_away_in_google(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-gone")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    google.revoked_grant = True
    openai.queue(call("gmail_search", {"query": "toldo"}, "c1"), say("Hay que reconectarlo."))
    chat = await _ask(client, account_id, h, "Buscá el toldo")
    assert "ya no acepta la conexión" in _told(openai)["error"]
    status = (await client.get(_url(account_id), headers=h)).json()
    assert (status["connected"], status["problem"]) == (True, "revoked")

    # The next question: no tools, and the Agent knows what to say.
    openai.queue(say("Hay que volver a conectarlo."))
    await _ask(client, account_id, h, "¿Y ahora?")
    assert not GMAIL_TOOLS & set(_tool_names(openai.requests[-1]))
    assert "tiene que volver a conectarlo" in openai.requests[-1]["messages"][0]["content"]

    # Connecting it again finds the chats where they were.
    google.revoked_grant = False
    r = await _connect(client, google, account_id, h)
    assert r.json()["problem"] is None
    assert await db_session.get(AgentThread, chat["id"]) is not None


async def test_the_daily_check_notices_and_forgets(client, db_session, google, openai):
    owner, h = await _seed(db_session, "-gm-daily")
    account_id = owner.account.id
    await _connect(client, google, account_id, h)
    openai.queue(call("gmail_search", {"query": "toldo"}, "c1"), say("Encontré uno."))
    chat = await _ask(client, account_id, h, "Buscá el toldo")
    link = await db_session.get(GmailMcpLink, account_id)

    await service.check_links(db_session)
    assert link.revoked_at is None
    google.revoked_grant = True
    await service.check_links(db_session)
    assert link.revoked_at is not None
    # A few days to connect it again; then nothing of it stays.
    await service.check_links(db_session)
    assert await db_session.get(AgentThread, chat["id"]) is not None
    link.revoked_at = datetime.now(UTC) - timedelta(days=8)
    db_session.add(link)
    await db_session.flush()
    await service.check_links(db_session)
    db_session.expire_all()
    assert await db_session.get(GmailMcpLink, account_id) is None
    assert await db_session.get(AgentThread, chat["id"]) is None


async def test_chats_from_before_the_encryption_still_read(client, db_session, google):
    owner, _ = await _seed(db_session, "-gm-legacy")
    thread = AgentThread(account_id=owner.account.id, user_id=owner.user.id, title="Vieja")
    db_session.add(thread)
    await db_session.flush()
    row = AgentMessage(thread_id=thread.id, role="user", content="x")
    db_session.add(row)
    await db_session.flush()
    plain = text(
        "UPDATE agent_messages SET content = 'Hola de antes', tool_calls = '[{\"id\": \"c\"}]' "
        "WHERE id = :id"
    )
    await db_session.exec(plain.bindparams(id=row.id))
    await db_session.refresh(row)
    assert (row.content, row.tool_calls, row.approval) == ("Hola de antes", [{"id": "c"}], None)
