"""End-to-end integration tests for external AI assistants (MCP + OAuth):
  * Default draft_mode on new accounts + 1-click send / discard in Bandeja
  * ``via: "mcp"`` + ``app_name`` authorship on sent messages & private notes
  * ``operate`` vs ``admin_write`` scope enforcement + ``mcp_audit_logs``
  * Cobranzas (billing), Empresas, Etapas, Origen, Notas de cierre,
    ``media_id`` attachments, ``get_working_hours`` with ``read``, and
    ``list_macros`` / ``execute_macro`` with machine tokens (no ``user_id``).
"""

from __future__ import annotations

import os
import secrets
from collections.abc import AsyncIterator
from datetime import date

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from httpx import ASGITransport, AsyncClient
from sqlalchemy import NullPool, delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.models_registry import import_all_models
from app.core.throttle import claim_mcp_call
from app.domains.accounts.models import Account
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.closing import service as closing_svc
from app.domains.contacts.models import Contact
from app.domains.contacts.service import ContactInboxBuilder
from app.domains.conversations.models import Message
from app.domains.conversations.service import (
    ConversationBuilderParams,
    create_conversation,
)
from app.domains.crm.models import STAGE_WON, CrmOpportunity, CrmPipeline, CrmStage
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.lifecycle import service as lifecycle_svc
from app.domains.macros.models import MACRO_VISIBILITY_GLOBAL, Macro
from app.domains.media_library.models import MediaAsset
from app.main import app
from app.mcp.audit import MCPAuditLog
from app.mcp.server import _call_key, build_server
from app.mcp.service import create_token

import_all_models()

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _clear_token_env():
    prev = os.environ.pop("MCP_BEARER_TOKEN", None)
    yield
    if prev is None:
        os.environ.pop("MCP_BEARER_TOKEN", None)
    else:
        os.environ["MCP_BEARER_TOKEN"] = prev


@pytest.fixture
async def mcp_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    created: list[int] = []
    try:
        sm = async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )
        async with sm() as session:
            session._mcp_accts = created  # type: ignore[attr-defined]
            yield session
        async with sm() as cleanup:
            if created:
                await cleanup.exec(  # type: ignore[call-overload]
                    delete(Account).where(Account.id.in_(created))  # type: ignore[union-attr]
                )
                await cleanup.commit()
    finally:
        await engine.dispose()


def _body(result):
    return result.structured_content or result.data


async def _seed_env(session: AsyncSession, suffix: str):
    uniq = f"{suffix}-{secrets.token_hex(4)}"
    owner = await AccountBuilder(
        session,
        AccountBuilderParams(
            email=f"owner{uniq}@ext.example.com",
            account_name=f"Ext{uniq}",
            user_full_name="Yamila Dueña",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    headers, new_tokens = create_new_auth_token(
        user_tokens=owner.user.tokens, uid=owner.user.uid
    )
    owner.user.tokens = new_tokens
    session.add(owner.user)
    inbox = (
        await InboxBuilder(
            session,
            InboxBuilderParams(
                account=owner.account,
                name="API",
                channel_type="api",
                channel_params={"webhook_url": "https://x.example.com"},
            ),
        ).perform()
    ).inbox
    contact = Contact(account_id=owner.account.id, name="Martín Cliente")
    session.add(contact)
    await session.flush()
    ci = await ContactInboxBuilder(
        session=session, contact=contact, inbox=inbox, source_id=f"src-{contact.id}"
    ).perform()
    conv = await create_conversation(
        session, contact_inbox=ci, params=ConversationBuilderParams()
    )
    session._mcp_accts.append(owner.account.id)  # type: ignore[attr-defined]
    return owner, headers.as_response_headers(), inbox, contact, conv


async def test_draft_mode_default_and_via_mcp_authorship_and_audit(mcp_session):
    owner, auth_headers, _inbox, _contact, conv = await _seed_env(mcp_session, "draft")
    # New accounts start with draft_mode=True, allow_operators=False.
    assert owner.account.settings["external_agents"] == {
        "allow_operators": False,
        "draft_mode": True,
    }
    tok = await create_token(
        mcp_session,
        account_id=owner.account.id,
        name="Claude",
        scope="operate",
        user_id=owner.user.id,
    )
    await mcp_session.commit()
    os.environ["MCP_BEARER_TOKEN"] = tok.token

    mcp = build_server()
    async with Client(mcp) as client:
        # Outgoing customer message becomes a draft instead of sending directly.
        res = _body(
            await client.call_tool(
                "send_message",
                {"conversation_id": conv.id, "content": "Borrador propuesto por Claude"},
            )
        )
        assert res["draft"] is True
        assert res["mcp_draft"]["app_name"] == "Claude"
        assert res["mcp_draft"]["author_name"] == "Yamila Dueña"

        # Private notes still go straight into the thread with via="mcp".
        note = _body(
            await client.call_tool(
                "add_private_note",
                {"conversation_id": conv.id, "content": "Nota interna del asistente"},
            )
        )
        assert note["private"] is True
        assert note["additional_attributes"]["via"] == "mcp"
        assert note["additional_attributes"]["app_name"] == "Claude"

        # ``operate`` scope cannot create campaigns or publications.
        with pytest.raises(ToolError):
            await client.call_tool(
                "create_campaign",
                {
                    "title": "Spam",
                    "inbox_id": conv.inbox_id,
                    "contact_ids": [conv.contact_id],
                    "message": "Hola",
                    "scheduled_at": "2030-01-01T10:00:00Z",
                },
            )

    # Verify draft is visible on conversation show and cleared on send / discard via HTTP API.
    account_id = owner.account.id
    display_id = conv.display_id
    mcp_session.expire_all()

    async def _override():
        yield mcp_session

    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            show = await http.get(
                f"/api/v1/accounts/{account_id}/conversations/{display_id}",
                headers=auth_headers,
            )
            assert show.status_code == 200
            assert show.json()["additional_attributes"]["mcp_draft"]["content"] == (
                "Borrador propuesto por Claude"
            )

            # Sending an outgoing message from Bandeja clears mcp_draft automatically.
            sent = await http.post(
                f"/api/v1/accounts/{account_id}/conversations/{display_id}/messages",
                headers=auth_headers,
                json={"content": "Borrador propuesto por Claude", "message_type": "outgoing"},
            )
            assert sent.status_code == 200
            after = await http.get(
                f"/api/v1/accounts/{account_id}/conversations/{display_id}",
                headers=auth_headers,
            )
            assert "mcp_draft" not in (after.json().get("additional_attributes") or {})
    finally:
        app.dependency_overrides.pop(get_session, None)

    # Audit log recorded both ok and denied calls.
    audits = (
        await mcp_session.exec(
            select(MCPAuditLog).where(MCPAuditLog.account_id == account_id)
        )
    ).all()
    statuses = {(a.tool_name, a.status) for a in audits}
    assert ("send_message", "ok") in statuses
    assert ("create_campaign", "denied") in statuses


async def test_billing_companies_lifecycle_origin_closing_media_and_macros(mcp_session):
    owner, _headers, inbox, contact, conv = await _seed_env(mcp_session, "stage2")
    owner.account.settings = {"external_agents": {"allow_operators": False, "draft_mode": False}}
    mcp_session.add(owner.account)

    # Seed CRM pipeline + won opportunity, lifecycle enabled, closing notes required,
    # a media library asset, and a global macro.
    pipeline = CrmPipeline(account_id=owner.account.id, name="Ventas", is_default=True)
    mcp_session.add(pipeline)
    await mcp_session.flush()
    won_stage = CrmStage(
        account_id=owner.account.id,
        pipeline_id=pipeline.id,
        name="Ganada",
        kind=STAGE_WON,
        position=1,
    )
    mcp_session.add(won_stage)
    await mcp_session.flush()
    opp = CrmOpportunity(
        account_id=owner.account.id,
        pipeline_id=pipeline.id,
        stage_id=won_stage.id,
        contact_id=contact.id,
        title="Curso anual",
        value=1000,
        currency="USD",
    )
    asset = MediaAsset(
        account_id=owner.account.id,
        kind="image",
        key=f"accounts/{owner.account.id}/folleto.jpg",
        filename="folleto.jpg",
        content_type="image/jpeg",
        size_bytes=1234,
    )
    macro = Macro(
        account_id=owner.account.id,
        name="Etiquetar VIP",
        visibility=MACRO_VISIBILITY_GLOBAL,
        actions=[{"action_name": "add_label", "action_params": ["vip"]}],
    )
    mcp_session.add_all([opp, asset, macro])
    await lifecycle_svc.save_settings(
        mcp_session, account_id=owner.account.id, enabled=True, stages=None
    )
    await closing_svc.save_settings(
        mcp_session,
        account_id=owner.account.id,
        enabled=True,
        required=True,
        categories=["Inscripto", "Consulta respondida"],
    )

    # Machine token WITHOUT user_id to verify macros + read tools don't crash.
    machine_tok = await create_token(
        mcp_session,
        account_id=owner.account.id,
        name="n8n-worker",
        scope="operate",
        user_id=None,
    )
    await mcp_session.commit()
    os.environ["MCP_BEARER_TOKEN"] = machine_tok.token

    mcp = build_server()
    async with Client(mcp) as client:
        # 1. get_working_hours works without admin scope.
        wh = _body(await client.call_tool("get_working_hours", {"inbox_id": inbox.id}))
        assert wh["inbox_id"] == inbox.id

        # 2. list_macros works with user_id=None (returns global macros), execute_macro gives clean error.
        macros = _body(await client.call_tool("list_macros", {}))["macros"]
        assert [m["name"] for m in macros] == ["Etiquetar VIP"]
        with pytest.raises(ToolError, match="user-bound"):
            await client.call_tool(
                "execute_macro", {"macro_id": macros[0]["id"], "conversation_ids": [conv.id]}
            )

        # 3. Companies + Lifecycle + Origin.
        comp = _body(
            await client.call_tool(
                "create_company", {"name": "Estudio Sur", "tax_id": "20-12345678-9"}
            )
        )
        linked = _body(
            await client.call_tool(
                "set_contact_company", {"contact_id": contact.id, "company_id": comp["id"]}
            )
        )
        assert linked["company_id"] == comp["id"]

        stages = _body(await client.call_tool("list_contact_stages", {}))
        first_key = stages["stages"][0]["key"]
        moved = _body(
            await client.call_tool(
                "set_contact_stage",
                {"contact_id": contact.id, "stage_key": first_key, "conversation_id": conv.id},
            )
        )
        assert moved["stage"]["key"] == first_key

        orig = _body(
            await client.call_tool(
                "set_contact_origin",
                {"contact_id": contact.id, "source": "referral", "detail": "Recomendado por Ana"},
            )
        )
        assert orig["origin"]["source"] == "referral"

        # 4. Cobranzas (installments + preview + payment + summary).
        bill = _body(
            await client.call_tool(
                "set_opportunity_billing",
                {
                    "opportunity_id": opp.id,
                    "payment_terms": "installments",
                    "count": 2,
                    "first_due_on": date.today().isoformat(),
                },
            )
        )
        assert len(bill["billing"]["installments"]) == 2
        prev = _body(
            await client.call_tool(
                "preview_payment",
                {"contact_id": contact.id, "amount": 500, "currency": "USD"},
            )
        )
        assert prev["allocated_total"] == 500.0
        paid = _body(
            await client.call_tool(
                "create_payment",
                {"contact_id": contact.id, "amount": 500, "currency": "USD", "method": "transfer"},
            )
        )
        assert paid["amount"] == 500.0
        summary = _body(await client.call_tool("get_receivables_summary", {}))
        assert summary["debtors_count"] == 1

        # 5. send_message with media_id + via="mcp".
        sent = _body(
            await client.call_tool(
                "send_message",
                {
                    "conversation_id": conv.id,
                    "content": "Acá va el folleto",
                    "attachments": [{"media_id": asset.id}],
                },
            )
        )
        assert sent["additional_attributes"]["via"] == "mcp"
        assert sent["additional_attributes"]["app_name"] == "n8n-worker"

        # 6. resolve_conversation enforces required closing reason and lists valid categories.
        with pytest.raises(ToolError, match="Inscripto"):
            await client.call_tool("resolve_conversation", {"conversation_id": conv.id})
        resolved = _body(
            await client.call_tool(
                "resolve_conversation",
                {
                    "conversation_id": conv.id,
                    "category": "Inscripto",
                    "closing_note": "Pagó primera cuota",
                },
            )
        )
        assert resolved["status"] == "resolved"


async def test_the_same_call_is_done_once(mcp_session):
    """A retry after a cut connection, or a loop: the note is written once and
    who repeats gets the first answer back."""
    owner, _headers, _inbox, _contact, conv = await _seed_env(mcp_session, "once")
    tokens = [
        await create_token(
            mcp_session,
            account_id=owner.account.id,
            name=name,
            scope="write",
            user_id=owner.user.id,
        )
        for name in ("Claude", "Otro")
    ]
    await mcp_session.commit()
    os.environ["MCP_BEARER_TOKEN"] = tokens[0].token
    note = {"conversation_id": conv.id, "content": "Llamar el lunes"}

    async def notes() -> int:
        rows = await mcp_session.exec(
            select(Message.id).where(Message.conversation_id == conv.id, Message.content == note["content"])
        )
        return len(rows.all())

    async with Client(build_server()) as client:
        first = _body(await client.call_tool("add_private_note", note))
        again = _body(await client.call_tool("add_private_note", note))
        assert "repeated_call" not in first
        assert again["id"] == first["id"]
        assert "already done" in again["repeated_call"]
        assert await notes() == 1

        # Other data is another call, and so is the same one from another assistant.
        await client.call_tool("add_private_note", {**note, "content": "Llamar el martes"})
        os.environ["MCP_BEARER_TOKEN"] = tokens[1].token
        await client.call_tool("add_private_note", note)
        assert await notes() == 2
        os.environ["MCP_BEARER_TOKEN"] = tokens[0].token

        # What was not done can be asked for again: an error, a reply left as a draft.
        for _ in range(2):
            with pytest.raises(ToolError, match="not found"):
                await client.call_tool("add_private_note", {**note, "conversation_id": 0})
        reply = {"conversation_id": conv.id, "content": "Hola"}
        for _ in range(2):
            assert "repeated_call" not in _body(await client.call_tool("send_message", reply))

        # Still running, or its worker died half way: nobody knows if it was done.
        assert await claim_mcp_call(_call_key(tokens[0].token, "create_label", {"title": "vip"})) is None
        with pytest.raises(ToolError, match="still running"):
            await client.call_tool("create_label", {"title": "vip"})

    logs = await mcp_session.exec(
        select(MCPAuditLog.status).where(
            MCPAuditLog.account_id == owner.account.id, MCPAuditLog.tool_name == "add_private_note"
        )
    )
    assert sorted(logs.all()) == ["error", "error", "ok", "ok", "ok", "repeated"]
