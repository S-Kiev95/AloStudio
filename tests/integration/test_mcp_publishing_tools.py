"""Integration tests for the MCP publishing tools."""

from __future__ import annotations

import json
import os
import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastmcp import Client
from sqlalchemy import NullPool, delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.models_registry import import_all_models
from app.domains.accounts.models import Account
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.inboxes.service import InboxBuilder, InboxBuilderParams
from app.domains.media_library.models import MediaAsset
from app.domains.notifications.mailer import build_notification_email
from app.domains.notifications.models import Notification
from app.domains.notifications.push import _push_payload
from app.domains.publishing import service as svc
from app.domains.publishing.adapters.youtube import YouTubeAdapter
from app.domains.publishing.models import (
    ChannelMetricSnapshot,
    PublicationSet,
    PublishingChannel,
)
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


async def _youtube_channel(session: AsyncSession, account_id: int) -> PublishingChannel:
    channel = PublishingChannel(
        account_id=account_id,
        network="youtube",
        name="Canal reservado",
        username="@reservado",
        avatar_url="https://yt3.example.com/cara.jpg",
        external_id="UCreservado",
        credentials={"access_token": "T", "refresh_token": "R"},
    )
    session.add(channel)
    await session.commit()
    return channel


def _video(channel: PublishingChannel) -> dict:
    return {
        "content": "Recorrida por el taller",
        "media": [{"type": "video", "url": "https://cdn.example.com/taller.mp4"}],
        "settings": {str(channel.id): {"title": "El taller", "privacy_status": "public"}},
    }


async def test_mcp_a_youtube_video_waits_for_a_person(mcp_session):
    owner, inbox = await _seed(mcp_session, suffix="-yt")
    page_id = await channel_id_of(mcp_session, inbox)
    channel = await _youtube_channel(mcp_session, owner.account.id)

    async def _reload():
        return await svc.get_publication(
            mcp_session, account_id=owner.account.id, publication_id=created["id"]
        )

    async def _notices() -> list[Notification]:
        return list(
            (
                await mcp_session.exec(
                    select(Notification).where(Notification.account_id == owner.account.id)
                )
            ).all()
        )

    async with Client(build_server()) as client:
        # Without a date it would go out in minutes; and it holds the whole post.
        created = _body(
            await client.call_tool(
                "create_publication",
                {"channel_ids": [page_id, channel.id], **_video(channel)},
            )
        )
        assert created["state"] == "draft"
        assert "una persona apruebe" in created["note"]
        assert created["targets"][1]["settings"]["title"] == "El taller"
        # The administrator hears about it, with a link that opens the post.
        (notice,) = await _notices()
        assert (notice.user_id, notice.meta) == (owner.user.id, {"title": "El taller"})
        opens = f"/accounts/{owner.account.id}/publications?publication={created['id']}"
        mail = build_notification_email(
            notification=notice, user=owner.user, conversation=None
        )
        assert "El taller" in mail["Subject"]
        assert opens in mail.get_body(("plain",)).get_content()
        push = json.loads(_push_payload(notification=notice, conversation=None))
        assert push["body"] == "El taller" and push["url"].endswith(opens)
        # Changed before anybody approved it: it was already waiting.
        await client.call_tool(
            "update_publication", {"publication_id": created["id"], "content": "Corregido"}
        )
        assert len(await _notices()) == 1

        # An administrator approves it in the panel; then the assistant edits it.
        approve = {"draft": False, "scheduled_for": datetime.now(UTC) + timedelta(days=1)}
        for change in (
            {"content": "Otro texto"},
            {"scheduled_for": (datetime.now(UTC) - timedelta(hours=1)).isoformat()},
            {"channel_ids": [channel.id]},
        ):
            approved = await svc.update_publication(
                mcp_session, publication=await _reload(), payload=approve
            )
            assert approved.state == "scheduled"
            await mcp_session.commit()
            edited = _body(
                await client.call_tool(
                    "update_publication", {"publication_id": created["id"], **change}
                )
            )
            assert edited["state"] == "draft", change
        assert len(await _notices()) == 1 + 3

        # What failed on YouTube isn't sent again either.
        publication = await _reload()
        (target,) = (
            await svc.targets_by_publication(mcp_session, publication_ids=[publication.id])
        )[publication.id]
        publication.state = target.state = "failed"
        mcp_session.add_all([publication, target])
        await mcp_session.commit()
        with pytest.raises(Exception, match="una persona"):
            await client.call_tool("retry_publication", {"publication_id": publication.id})
    assert (await _reload()).state == "failed"


async def test_mcp_shows_nothing_youtube_returned(mcp_session, monkeypatch):
    owner, _inbox = await _seed(mcp_session, suffix="-ytdata")
    account_id = owner.account.id
    channel = await _youtube_channel(mcp_session, account_id)
    video = _video(channel)
    options = {**video["settings"][str(channel.id)], "playlist_id": "PLreservado"}
    publication = await svc.create_publication(
        mcp_session,
        account_id=account_id,
        payload={
            "content": video["content"],
            "media": video["media"],
            "targets": [{"channel_id": channel.id, "settings": options}],
        },
    )
    (target,) = (
        await svc.targets_by_publication(mcp_session, publication_ids=[publication.id])
    )[publication.id]
    publication.state = target.state = "published"
    publication.published_at = target.published_at = datetime.now(UTC) - timedelta(hours=1)
    target.external_id = "VIDEOreservado"
    target.permalink = "https://youtu.be/VIDEOreservado"
    target.metrics = {"views": 987654}
    target.metrics_error = "motivo reservado"
    target.extra = {"warnings": ["aviso reservado"]}
    mcp_session.add_all(
        [
            publication,
            target,
            ChannelMetricSnapshot(
                account_id=account_id,
                channel_id=channel.id,
                network="youtube",
                date=datetime.now(UTC).date(),
                metrics={"followers": 987654},
            ),
            PublicationSet(
                account_id=account_id,
                name="Videos",
                payload={"targets": [{"channel_id": channel.id, "settings": options}]},
            ),
        ]
    )
    await mcp_session.commit()

    async def _asked(self, session, target):
        raise AssertionError("YouTube was asked for an assistant")

    monkeypatch.setattr(YouTubeAdapter, "fetch_post_metrics", _asked)
    one = {"publication_id": publication.id}
    async with Client(build_server()) as client:
        seen = [
            _body(await client.call_tool(name, arguments))
            for name, arguments in (
                ("list_publication_channels", {}),
                ("list_publications", {}),
                ("show_publication", one),
                ("refresh_publication_metrics", one),
                ("list_publication_sets", {}),
                ("get_publishing_analytics", {}),
                ("get_publishing_analytics", {"channel_id": channel.id}),
            )
        ]
        # Its errors don't name the channel either.
        errors = []
        for status in ("active", "reconnect"):
            channel.status = status
            mcp_session.add(channel)
            await mcp_session.commit()
            with pytest.raises(Exception, match="YouTube") as refused:
                await client.call_tool(
                    "create_publication",
                    {"channel_ids": [channel.id], "media": video["media"]},
                )
            errors.append(str(refused.value))
        assert "título" in errors[0] and "volver a conectar" in errors[1]

    said = json.dumps([seen, errors])
    assert "reservado" not in said
    assert "yt3.example.com" not in said
    assert "987654" not in said
    # It does see its own post, and the channel to prepare another one for.
    channels, _listed, shown, *_rest, summary = seen
    (target,) = shown["targets"]
    assert (target["state"], target["settings"]["title"]) == ("published", "El taller")
    names = {c["id"]: c["name"] for c in channels["channels"]}
    assert names[channel.id] == "YouTube"
    assert (summary["totals"]["posts"], summary["channels"]) == (0, [])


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
