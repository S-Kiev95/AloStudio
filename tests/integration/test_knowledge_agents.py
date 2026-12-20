"""The agents use the knowledge base (F19, pasos 2 y 3): the chat and voice
AIs as the customer they talk with, the MCP as the user or the account.
Each one only reaches what that customer or user may read."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlmodel import select

from app.core import llm
from app.core.config import get_settings
from app.domains.ai_agent import service as ai
from app.domains.calls import voice
from app.domains.contacts.models import Contact
from app.domains.knowledge import service as knowledge
from app.domains.knowledge.models import KnowledgeQuery
from tests.integration import test_knowledge as knowledge_tests
from tests.integration import test_voice_tools as voice_tool_tests
from tests.integration.test_ai_agent import (
    _ai_bot,
    _call,
    _conversation,
    _inbox,
    _incoming,
    _member,
    _seed_user,
    _web_inbox,
)
from tests.integration.test_voice_tools import _allow, _answered

pytestmark = pytest.mark.integration

store = knowledge_tests.store
# The voice tests' world: an account with a WhatsApp inbox and a caller.
broadcasts = voice_tool_tests.broadcasts
client = voice_tool_tests.client
seeded = voice_tool_tests.seeded
voice_ready = voice_tool_tests.voice_ready
queued = voice_tool_tests.queued


class Recorder:
    """A scripted model that also records the tools it was offered."""

    def __init__(self) -> None:
        self.replies: list[dict[str, Any]] = []
        self.calls: list[list[dict[str, Any]]] = []
        self.tools: list[list[str]] = []

    async def __call__(self, *, messages, tools=None, tool_choice=None) -> dict[str, Any]:
        self.calls.append(list(messages))
        self.tools.append([t["function"]["name"] for t in tools or []])
        return self.replies.pop(0)


@pytest.fixture
def recorder(monkeypatch) -> Recorder:
    fake = Recorder()
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test")
    monkeypatch.setattr(llm, "chat_completion", fake)
    return fake


async def _queries(db_session, account_id: int) -> list[KnowledgeQuery]:
    return list(
        (
            await db_session.exec(
                select(KnowledgeQuery).where(KnowledgeQuery.account_id == account_id).order_by(KnowledgeQuery.id)
            )
        ).all()
    )


async def _doc(db_session, account_id: int, filename: str, text: str, **audience: Any):
    doc = await knowledge.create_document(
        db_session,
        account_id=account_id,
        filename=filename,
        content_type="text/plain",
        data=text.encode(),
        title=audience.pop("title", None),
        customers=audience.pop("customers", "all"),
        contact_id=audience.pop("contact_id", None),
        team=audience.pop("team", "all"),
        user_ids=audience.pop("user_ids", []),
        team_ids=audience.pop("team_ids", []),
        uploaded_by_id=None,
    )
    assert await knowledge.process_document(db_session, doc.id) == "ready"
    return doc


# ---------------------------------------------------------------------------
# Chat with customers (paso 2)
# ---------------------------------------------------------------------------
async def test_the_chat_ai_searches_only_its_customers_documents(db_session, store, recorder, monkeypatch):
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, _ = await _seed_user(db_session, "kb-chat")
    inbox = await _inbox(db_session, owner, auto_assign=False)
    await _ai_bot(db_session, owner, inbox)
    conv = await _conversation(db_session, owner, inbox)
    beto = Contact(account_id=owner.account.id, name="Beto")
    db_session.add(beto)
    await db_session.flush()
    await _doc(
        db_session, owner.account.id, "ana.txt", "Contrato de Ana: cuota mensual de 3200 pesos.",
        title="Contrato de Ana", customers="contact", contact_id=conv.contact_id,
    )
    await _doc(
        db_session, owner.account.id, "beto.txt", "Contrato de Beto: cuota mensual de 9999 pesos.",
        title="Contrato de Beto", customers="contact", contact_id=beto.id,
    )
    message = await _incoming(db_session, conv, "¿Cuánto es mi cuota del contrato?")

    recorder.replies = [
        _call("search_knowledge", {"query": "cuota mensual contrato"}),
        {"content": "Según tu contrato, la cuota es de 3200 pesos."},
    ]
    reply = await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    assert reply is not None
    assert "search_knowledge" in recorder.tools[0]
    assert "search_knowledge" in recorder.calls[0][0]["content"]  # the rule in the prompt
    result = json.loads(recorder.calls[1][-1]["content"])
    assert [r["document"] for r in result["results"]] == ["Contrato de Ana"]
    assert "9999" not in recorder.calls[1][-1]["content"]
    # Kept: the chat AI read Ana's contract for Ana (paso 5).
    [kept] = await _queries(db_session, owner.account.id)
    ana_doc = (await knowledge.list_documents(db_session, knowledge.Viewer(account_id=owner.account.id, is_admin=True)))
    ana_id = next(d.id for d in ana_doc if d.title == "Contrato de Ana")
    assert (kept.via, kept.contact_id, kept.user_id, kept.document_ids) == ("chat", conv.contact_id, None, [ana_id])
    assert kept.query == "cuota mensual contrato"


async def test_on_a_website_a_customers_documents_wait_for_the_code(
    db_session, store, recorder, monkeypatch
):
    """The team may have joined a stranger to Ana, who said they were her."""
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, _ = await _seed_user(db_session, "kb-web")
    inbox = await _web_inbox(db_session, owner)
    await _ai_bot(db_session, owner, inbox)
    conv = await _conversation(db_session, owner, inbox)
    await _doc(
        db_session, owner.account.id, "ana.txt", "Contrato de Ana: cuota mensual de 3200 pesos.",
        title="Contrato de Ana", customers="contact", contact_id=conv.contact_id,
    )
    await _doc(
        db_session, owner.account.id, "precios.txt", "La cuota mensual de cada curso.", title="Precios"
    )

    async def read() -> list[str]:
        message = await _incoming(db_session, conv, "¿Cuánto es mi cuota mensual?")
        recorder.replies = [
            _call("search_knowledge", {"query": "cuota mensual"}),
            {"content": "Listo."},
        ]
        await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)
        results = json.loads(recorder.calls[-1][-1]["content"])["results"]
        return sorted(r["document"] for r in results)

    assert await read() == ["Precios"]
    conv.contact_inbox.hmac_verified = True
    db_session.add(conv.contact_inbox)
    await db_session.flush()
    assert await read() == ["Contrato de Ana", "Precios"]


async def test_without_documents_for_the_customer_the_tool_is_not_offered(
    db_session, store, recorder, monkeypatch
):
    monkeypatch.setattr("app.workers.ai_agent.enqueue_after_commit", lambda *a, **k: None)
    owner, _ = await _seed_user(db_session, "kb-chat-none")
    inbox = await _inbox(db_session, owner, auto_assign=False)
    await _ai_bot(db_session, owner, inbox)
    conv = await _conversation(db_session, owner, inbox)
    await _doc(db_session, owner.account.id, "costos.txt", "Margen: 40 por ciento.", customers="none")
    message = await _incoming(db_session, conv, "¿Cuál es el margen?")

    # The model tries it anyway: refused, nothing read.
    recorder.replies = [
        _call("search_knowledge", {"query": "margen"}),
        {"content": "No tengo esa información."},
    ]
    await ai.answer(db_session, conversation_id=conv.id, message_id=message.id)

    assert "search_knowledge" not in recorder.tools[0]
    assert "search_knowledge" not in recorder.calls[0][0]["content"]
    assert "no existe" in recorder.calls[1][-1]["content"]
    assert "40 por ciento" not in recorder.calls[1][-1]["content"]


# ---------------------------------------------------------------------------
# Voice (paso 2)
# ---------------------------------------------------------------------------
async def test_the_voice_ai_searches_for_the_caller(db_session, seeded, voice_ready, queued, store):
    await _allow(db_session, seeded)
    account_id = seeded["inbox"].account_id
    other = Contact(account_id=account_id, name="Otro cliente")
    db_session.add(other)
    await db_session.flush()
    await _doc(
        db_session, account_id, "reglamento.txt",
        "Reglamento: la secretaría atiende de lunes a viernes de 8 a 20.", title="Reglamento",
    )
    await _doc(
        db_session, account_id, "otro.txt", "Contrato del otro cliente: atiende un asesor privado de 8 a 20.",
        title="Contrato ajeno", customers="contact", contact_id=other.id,
    )

    sent, _call_row = await _answered(db_session, seeded)

    assert "search_knowledge" in [tool["name"] for tool in sent["tools"]]
    assert "search_knowledge" in sent["instructions"]
    result = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="search_knowledge",
        arguments={"query": "¿a qué hora atienden?"},
    )
    assert [r["document"] for r in result["results"]] == ["Reglamento"]
    [kept] = await _queries(db_session, account_id)
    assert (kept.via, kept.contact_id) == ("voice", _call_row.contact_id)


async def test_with_a_free_gemini_key_the_voice_ai_reads_only_what_is_for_everyone(
    db_session, seeded, voice_ready, queued, store, monkeypatch
):
    """On Gemini's free tier Google may keep what the AI reads: a document of
    the caller alone is personal data, so only the ones for everyone."""
    monkeypatch.setattr(voice_ready, "voice_ai_no_personal_data", True)
    await _allow(db_session, seeded)
    account_id = seeded["inbox"].account_id
    _sent, call_row = await _answered(db_session, seeded)
    await _doc(
        db_session, account_id, "contrato.txt", "Contrato de Lucía: su asesora atiende de 8 a 20.",
        title="Su contrato", customers="contact", contact_id=call_row.contact_id,
    )
    assert await knowledge.any_for_customer(db_session, account_id, call_row.contact_id)
    assert not await knowledge.any_for_customer(
        db_session, account_id, call_row.contact_id, shared_only=True
    )
    await _doc(
        db_session, account_id, "reglamento.txt",
        "Reglamento: la secretaría atiende de lunes a viernes de 8 a 20.", title="Reglamento",
    )

    result = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="search_knowledge",
        arguments={"query": "¿a qué hora atienden?"},
    )
    assert [r["document"] for r in result["results"]] == ["Reglamento"]
    # Still kept as this caller's question, for the team.
    [kept] = await _queries(db_session, account_id)
    assert kept.contact_id == call_row.contact_id


async def test_the_voice_ai_reads_the_row_that_answers(db_session, seeded, voice_ready, queued, store):
    """A list of courses fits in one piece, longer than what the AI reads of
    it: it must read the course it asked for, not the first ones."""
    await _allow(db_session, seeded)
    courses = "\n".join(
        f"Curso de {name}: 8 meses, {n} cuotas de {7000 + n}. {'Incluye materiales y práctica. ' * 12}"
        for n, name in enumerate(("Contabilidad", "Marketing", "Sueldos", "Soldadura", "Inglés"), 1)
    )
    await _doc(db_session, seeded["account"].id, "cursos.txt", courses, title="Cursos")
    await _answered(db_session, seeded)
    result = await voice.run_tool(
        db_session,
        provider_call_id="wacid.ABC",
        name="search_knowledge",
        arguments={"query": "cuánto cuesta el curso de inglés"},
    )
    assert "5 cuotas de 7005" in result["results"][0]["text"]


async def test_without_documents_the_voice_ai_has_no_such_tool(db_session, seeded, voice_ready, queued, store):
    await _allow(db_session, seeded)
    sent, _call_row = await _answered(db_session, seeded)
    assert "search_knowledge" not in [tool["name"] for tool in sent["tools"]]
    assert "search_knowledge" not in sent["instructions"]


# ---------------------------------------------------------------------------
# MCP: the panel's Agent, OAuth apps and account tokens (paso 3)
# ---------------------------------------------------------------------------
async def _mcp(db_session, user, account, *, user_scoped: bool, tool: str, args: dict[str, Any]):
    from app.domains.agent.service import _mcp_server
    from app.mcp.context import MCPContext, bind_mcp_context, reset_mcp_context

    found = await _mcp_server().get_tool(tool)
    binding = bind_mcp_context(
        MCPContext(user=user, account=account, scope="read", session=db_session, user_scoped=user_scoped)
    )
    try:
        result = await found.run(args)
    finally:
        reset_mcp_context(binding)
    return result.structured_content


async def test_mcp_searches_with_the_users_permissions(db_session, store):
    owner, _ = await _seed_user(db_session, "kb-mcp")
    inbox = await _inbox(db_session, owner)
    seller, _ = await _member(db_session, owner, inbox, "kb-mcp-ventas")
    other, _ = await _member(db_session, owner, inbox, "kb-mcp-otro")
    account_id = owner.account.id
    await _doc(db_session, account_id, "a.txt", "Horario de verano: de 9 a 14.", title="Horario", team="all")
    await _doc(
        db_session, account_id, "b.txt", "Comisiones de verano: 5 por ciento.", title="Comisiones",
        team="some", user_ids=[seller.id],
    )
    await _doc(db_session, account_id, "c.txt", "Márgenes de verano: 40 por ciento.", title="Márgenes", team="admins")

    async def titles(user, *, user_scoped: bool) -> set[str]:
        out = await _mcp(
            db_session, user, owner.account, user_scoped=user_scoped,
            tool="search_knowledge", args={"query": "verano"},
        )
        return {r["title"] for r in out["results"]}

    assert await titles(seller, user_scoped=True) == {"Horario", "Comisiones"}
    assert await titles(other, user_scoped=True) == {"Horario"}
    assert await titles(owner.user, user_scoped=True) == {"Horario", "Comisiones", "Márgenes"}
    # An account MCP token keeps the whole account, as every tool does.
    assert await titles(other, user_scoped=False) == {"Horario", "Comisiones", "Márgenes"}
    # Who asked: the person, or nobody in particular for an account token.
    kept = await _queries(db_session, account_id)
    assert [(q.via, q.user_id, q.contact_id) for q in kept] == [
        ("mcp", seller.id, None),
        ("mcp", other.id, None),
        ("mcp", owner.user.id, None),
        ("mcp", None, None),
    ]

    listed = await _mcp(
        db_session, other, owner.account, user_scoped=True, tool="list_knowledge_documents", args={}
    )
    assert [d["title"] for d in listed["documents"]] == ["Horario"]
