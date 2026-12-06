"""How a new post usually does (F18, etapa 9): the channel's post history
from Instagram (Graph mocked with respx), the daily sync and the range the
editor shows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from sqlmodel import select

from app.core.auth.devise_token_auth import create_new_auth_token
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.publishing import expected
from app.domains.publishing.models import ChannelPost
from tests.integration._publishing import channel_of
from tests.integration.test_publishing_analytics import _graph, _seed, client  # noqa: F401

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


def _media(n: int, *, days_ago: float, product: str = "FEED", media_type: str = "IMAGE"):
    return {
        "id": f"M{n}",
        "media_type": media_type,
        "media_product_type": product,
        "timestamp": (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S+0000"),
    }


@respx.mock
async def test_the_history_lists_the_posts_and_reads_the_settled_ones(db_session):
    _owner, _page, insta, _ = await _seed(db_session, "-hx1")
    channel = await channel_of(db_session, insta)
    page_two = f"{_graph()}/next-page"
    listing = respx.get(url__regex=rf"{_graph()}/1784\w+/media").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    _media(1, days_ago=2, product="REELS", media_type="VIDEO"),
                    _media(2, days_ago=10, media_type="CAROUSEL_ALBUM"),
                    # A story-like product isn't history.
                    {**_media(9, days_ago=11), "media_product_type": "STORY"},
                ],
                "paging": {"next": page_two},
            },
        )
    )
    respx.get(page_two).mock(
        return_value=httpx.Response(
            200,
            json={"data": [_media(3, days_ago=20), _media(4, days_ago=400)]},
        )
    )
    insights = respx.get(url__regex=rf"{_graph()}/M\d/insights").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"name": "reach", "values": [{"value": 120}]},
                    {"name": "views", "values": [{"value": 300}]},
                ]
            },
        )
    )

    listed, read = await expected.sync_channel(db_session, channel, now=NOW)

    assert listing.called
    # M4 is older than the history window: the listing stops there.
    assert listed == 3
    rows = {
        r.external_id: r
        for r in (
            await db_session.exec(select(ChannelPost).where(ChannelPost.channel_id == channel.id))
        ).all()
    }
    assert {k: v.kind for k, v in rows.items()} == {"M1": "reel", "M2": "carousel", "M3": "image"}
    # The 2-day-old reel isn't settled yet: only M2 and M3 are read.
    assert read == 2
    assert sorted(c.request.url.path.split("/")[-2] for c in insights.calls) == ["M2", "M3"]
    assert rows["M2"].metrics == {"reach": 120, "views": 300}
    assert rows["M1"].metrics == {}

    # The next day nothing settled is read again.
    _, read_again = await expected.sync_channel(db_session, channel, now=NOW + timedelta(days=1))
    assert read_again == 0


@respx.mock
async def test_a_token_problem_stops_reading_the_channel(db_session):
    _owner, _page, insta, _ = await _seed(db_session, "-hx2")
    channel = await channel_of(db_session, insta)
    respx.get(url__regex=rf"{_graph()}/1784\w+/media").mock(
        return_value=httpx.Response(
            200, json={"data": [_media(n, days_ago=10 + n) for n in range(1, 4)]}
        )
    )
    insights = respx.get(url__regex=rf"{_graph()}/M\d/insights").mock(
        return_value=httpx.Response(
            400, json={"error": {"code": 190, "message": "Error validating access token"}}
        )
    )

    listed, read = await expected.sync_channel(db_session, channel, now=NOW)

    assert (listed, read) == (3, 0)
    # Only the newest settled post was tried: the rest would fail the same.
    assert {c.request.url.path.split("/")[-2] for c in insights.calls} == {"M1"}


async def _history(db_session, channel, *, kind: str, reaches: list[int], start: int = 0):
    for n, reach in enumerate(reaches):
        db_session.add(
            ChannelPost(
                account_id=channel.account_id,
                channel_id=channel.id,
                external_id=f"{kind}-{start + n}",
                kind=kind,
                published_at=NOW - timedelta(days=10 + n),
                metrics={"reach": reach, "interactions": reach // 10},
                metrics_updated_at=NOW,
            )
        )
    await db_session.flush()


async def test_the_range_comes_from_the_same_kind(db_session):
    _owner, _page, insta, _ = await _seed(db_session, "-hx3")
    channel = await channel_of(db_session, insta)
    await _history(
        db_session, channel, kind="reel", reaches=[100, 200, 300, 400, 500, 600, 700, 800]
    )
    await _history(db_session, channel, kind="image", reaches=[10, 20, 30])

    reel = await expected.expected(db_session, channel, kind="reel", now=NOW)
    assert reel["ready"] and reel["same_kind"]
    assert reel["posts"] == 8
    assert reel["figures"]["reach"] == {"low": 275, "mid": 450, "high": 625}
    assert reel["figures"]["interactions"]["mid"] == 45
    # Views aren't reported by these posts: left out, not zero.
    assert "views" not in reel["figures"]

    # Only 3 images: it says so by using every kind.
    image = await expected.expected(db_session, channel, kind="image", now=NOW)
    assert image["ready"] and not image["same_kind"]
    assert image["posts"] == 11


async def test_too_little_history_says_how_much_there_is(db_session):
    _owner, _page, insta, _ = await _seed(db_session, "-hx4")
    channel = await channel_of(db_session, insta)
    await _history(db_session, channel, kind="image", reaches=[10, 20, 30])

    assert await expected.expected(db_session, channel, kind="image", now=NOW) == {
        "ready": False,
        "posts": 3,
        "needed": expected.MIN_POSTS,
        "hours": None,
    }


async def test_the_editor_endpoint(client, db_session):  # noqa: F811
    owner, _page, insta, h = await _seed(db_session, "-hx5")
    channel = await channel_of(db_session, insta)
    await _history(db_session, channel, kind="carousel", reaches=list(range(100, 900, 100)))

    url = f"/api/v1/accounts/{owner.account.id}/publications/channels/{channel.id}/expected"
    r = await client.get(url, headers=h, params={"kind": "carousel"})
    assert r.status_code == 200, r.text
    assert r.json()["ready"] is True
    # The best time of day comes along; 8 posts are too few for it.
    assert r.json()["hours"]["ready"] is False

    # An unknown kind still answers, from every kind.
    r = await client.get(url, headers=h, params={"kind": "story"})
    assert r.json()["same_kind"] is False

    # Another account's channel is not found.
    other = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="otra-hx6@stats.example.com",
            account_name="OTRA-hx6",
            user_full_name="Otra",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    other_h, tokens = create_new_auth_token(user_tokens=other.user.tokens, uid=other.user.uid)
    other.user.tokens = tokens
    db_session.add(other.user)
    await db_session.flush()
    r = await client.get(
        f"/api/v1/accounts/{other.account.id}/publications/channels/{channel.id}/expected",
        headers=other_h.as_response_headers(),
    )
    assert r.status_code == 404


MONTEVIDEO = ZoneInfo("America/Montevideo")


async def _at_hour(db_session, channel, *, local_hour: int, reach: int, count: int, tag: str):
    for n in range(count):
        local = datetime(2026, 11, 1 + n, local_hour, 30, tzinfo=MONTEVIDEO)
        db_session.add(
            ChannelPost(
                account_id=channel.account_id,
                channel_id=channel.id,
                external_id=f"{tag}-{n}",
                kind="image",
                published_at=local.astimezone(UTC),
                metrics={"reach": reach},
                metrics_updated_at=NOW,
            )
        )
    await db_session.flush()


async def test_the_best_time_of_day_in_the_accounts_zone(db_session):
    _owner, _page, insta, _ = await _seed(db_session, "-hx7")
    channel = await channel_of(db_session, insta)
    # 16:30 in Montevideo is 19:30 UTC: still "tarde" for the account.
    await _at_hour(db_session, channel, local_hour=16, reach=200, count=6, tag="t")
    await _at_hour(db_session, channel, local_hour=9, reach=60, count=6, tag="m")
    await _at_hour(db_session, channel, local_hour=21, reach=100, count=10, tag="n")
    # Too few at noon to say anything about it.
    await _at_hour(db_session, channel, local_hour=13, reach=900, count=2, tag="d")

    hours = (await expected.expected(db_session, channel, kind="image", zone=MONTEVIDEO, now=NOW))[
        "hours"
    ]

    assert hours["ready"] and hours["timezone"] == "America/Montevideo"
    assert hours["posts"] == 24
    by_key = {s["key"]: s for s in hours["slots"]}
    assert set(by_key) == {"manana", "tarde", "noche"}
    assert by_key["tarde"] == {"key": "tarde", "from": 15, "to": 19, "posts": 6, "lift": 100}
    assert by_key["manana"]["lift"] == -40
    assert by_key["noche"]["lift"] == 0
    assert hours["best"] == "tarde"


async def test_no_best_time_without_a_clear_difference(db_session):
    _owner, _page, insta, _ = await _seed(db_session, "-hx8")
    channel = await channel_of(db_session, insta)
    await _at_hour(db_session, channel, local_hour=10, reach=105, count=10, tag="m")
    await _at_hour(db_session, channel, local_hour=20, reach=100, count=10, tag="n")

    hours = expected.best_hours(
        list(
            (
                await db_session.exec(
                    select(ChannelPost).where(ChannelPost.channel_id == channel.id)
                )
            ).all()
        ),
        MONTEVIDEO,
    )
    assert hours["ready"] and hours["best"] is None

    # Fewer than 20 measured posts: it only says how many there are.
    few = expected.best_hours(
        list(
            (
                await db_session.exec(
                    select(ChannelPost).where(ChannelPost.channel_id == channel.id)
                )
            ).all()
        )[:12],
        MONTEVIDEO,
    )
    assert few == {"ready": False, "posts": 12, "needed": expected.HOURS_MIN_POSTS}
