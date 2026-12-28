"""Integration tests for the MCP publishing tools."""

from __future__ import annotations

import os
import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastmcp import Client
from sqlalchemy import NullPool, delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.models_registry import import_all_models
from app.domains.accounts.models import Account
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.media_library.models import MediaAsset
from app.domains.publishing.models import ChannelMetricSnapshot
from app.mcp.server import build_server
from app.mcp.service import create_token
from tests.integration._publishing import channel_id_of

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
    engine = create_async_engine(
        get_settings().database_url, poolclass=NullPool
    )
    created: list[int] = []
    try:
        sm = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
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


async def _seed(session: AsyncSession, *, suffix: str, scope: str = "write"):
    suffix = f"{suffix}-{secrets.token_hex(4)}"
    owner = await AccountBuilder(
        session,
        AccountBuilderParams(
            email=f"admin{suffix}@mcppub.example.com",
            account_name=f"MCPPUB{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    inbox = (
        await InboxBuilder(
            session,
            InboxBuilderParams(
                account=owner.account,
                name="Pagina MCP",
                channel_type="facebook",
                channel_params={
                    "page_id": f"P{suffix}",
                    "page_access_token": "t",
                },
            ),
        ).perform()
    ).inbox
    token = await create_token(
        session,
        account_id=owner.account.id,
        name=f"agent{suffix}",
        scope=scope,
        user_id=owner.user.id,
    )
    await session.commit()
    session._mcp_accts.append(owner.account.id)  # type: ignore[attr-defined]
    os.environ["MCP_BEARER_TOKEN"] = token.token
    return owner, inbox


def _body(result):
    return result.structured_content or result.data


async def test_mcp_schedule_list_and_cancel(mcp_session):
    _owner, inbox = await _seed(mcp_session, suffix="-flow")
    when = datetime.now(UTC) + timedelta(days=2)

    async with Client(build_server()) as client:
        channels = _body(await client.call_tool("list_publication_channels", {}))
        (channel,) = channels["channels"]
        assert (channel["inbox_id"], channel["network"], channel["name"]) == (
            inbox.id,
            "facebook_page",
            "Pagina MCP",
        )
        assert channel["status"] == "active"
        assert "credentials" not in channel

        created = _body(
            await client.call_tool(
                "create_publication",
                {
                    "channel_ids": [channel["id"]],
                    "content": "Promo del agente",
                    "scheduled_for": when.isoformat(),
                },
            )
        )
        assert created["state"] == "scheduled"
        assert created["targets"][0]["channel"]["inbox_id"] == inbox.id

        listed = _body(
            await client.call_tool(
                "list_publications",
                {
                    "from": (when - timedelta(hours=1)).isoformat(),
                    "to": (when + timedelta(hours=1)).isoformat(),
                },
            )
        )
        assert [p["id"] for p in listed["publications"]] == [created["id"]]

        deleted = _body(
            await client.call_tool(
                "cancel_publication", {"publication_id": created["id"]}
            )
        )
        assert deleted == {"deleted": created["id"]}


async def test_mcp_changing_channels_keeps_their_options(mcp_session):
    _owner, inbox = await _seed(mcp_session, suffix="-keep")
    channel_id = await channel_id_of(mcp_session, inbox)
    await mcp_session.commit()

    async with Client(build_server()) as client:
        created = _body(
            await client.call_tool(
                "create_publication",
                {
                    "channel_ids": [channel_id],
                    "content": "Promo",
                    "scheduled_for": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
                    "settings": {str(channel_id): {"post_type": "reels"}},
                },
            )
        )
        updated = _body(
            await client.call_tool(
                "update_publication",
                {"publication_id": created["id"], "channel_ids": [channel_id]},
            )
        )
    assert updated["targets"][0]["settings"] == {"post_type": "reels"}


async def test_mcp_dates_without_an_offset_are_the_accounts_local_time(mcp_session):
    owner, inbox = await _seed(mcp_session, suffix="-zone")
    owner.account.custom_attributes = {"timezone": "America/Montevideo"}
    mcp_session.add(owner.account)
    channel_id = await channel_id_of(mcp_session, inbox)
    await mcp_session.commit()
    typed = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0, tzinfo=None)

    async with Client(build_server()) as client:
        created = _body(
            await client.call_tool(
                "create_publication",
                {
                    "channel_ids": [channel_id],
                    "content": "Promo",
                    "scheduled_for": typed.isoformat(),
                },
            )
        )

    assert datetime.fromisoformat(created["scheduled_for"]) == typed.replace(
        tzinfo=ZoneInfo("America/Montevideo")
    )


async def test_mcp_lists_the_media_library(mcp_session):
    owner, _inbox = await _seed(mcp_session, suffix="-media")
    asset = MediaAsset(
        account_id=owner.account.id,
        kind="image",
        key=f"accounts/{owner.account.id}/uploads/x/foto.jpg",
        filename="foto.jpg",
        content_type="image/jpeg",
        size_bytes=10,
    )
    mcp_session.add(asset)
    await mcp_session.commit()

    async with Client(build_server()) as client:
        listed = _body(await client.call_tool("list_media", {}))

    (item,) = listed["media"]
    assert item["id"] == asset.id
    assert item["kind"] == "image"


async def test_mcp_reports_publishing_analytics(mcp_session):
    owner, inbox = await _seed(mcp_session, suffix="-stats")
    mcp_session.add(
        ChannelMetricSnapshot(
            account_id=owner.account.id,
            channel_id=await channel_id_of(mcp_session, inbox),
            network="facebook_page",
            date=datetime.now(UTC).date(),
            metrics={"followers": 321},
        )
    )
    await mcp_session.commit()

    async with Client(build_server()) as client:
        report = _body(await client.call_tool("get_publishing_analytics", {}))

    assert report["totals"]["posts"] == 0
    (channel,) = report["channels"]
    assert channel["channel"]["inbox_id"] == inbox.id
    assert channel["followers"] == 321


async def test_mcp_validation_errors_reach_the_agent(mcp_session):
    _owner, inbox = await _seed(mcp_session, suffix="-err")
    channel_id = await channel_id_of(mcp_session, inbox)
    await mcp_session.commit()

    async with Client(build_server()) as client:
        with pytest.raises(Exception, match="texto o al menos"):
            await client.call_tool(
                "create_publication", {"channel_ids": [channel_id], "content": ""}
            )


async def test_mcp_create_requires_write_scope(mcp_session):
    _owner, inbox = await _seed(mcp_session, suffix="-ro", scope="read")

    async with Client(build_server()) as client:
        with pytest.raises(Exception, match="requires 'admin_write'"):
            await client.call_tool(
                "create_publication",
                {"channel_ids": [await channel_id_of(mcp_session, inbox)], "content": "no"},
            )
