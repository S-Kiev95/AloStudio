"""Integration tests for the Help-Center search by meaning.

  * ``reindex_article`` — a vector per section of the article, replacing any
    prior rows (OpenAI mocked via respx).
  * ``vector_search`` — the articles with the closest section, over stored
    vectors.
  * the public ``/hc/<slug>/articles?query=`` route: by meaning when the
    key is set, ILIKE fallback when it isn't (or when OpenAI errors).

OpenAI HTTP is always mocked; the pgvector round-trip is real.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.llm import EMBEDDING_DIM
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.portals.embeddings import (
    _MAX_SECTIONS,
    _SECTION_CHARS,
    _sections,
    enqueue_reindex_portal,
    reindex_article,
    vector_search,
)
from app.domains.portals.models import (
    ARTICLE_STATUS_PUBLISHED,
    Article,
    ArticleEmbedding,
    Category,
    Portal,
)
from app.domains.portals.service import create_article, update_article
from app.domains.teams import models as _teams  # noqa: F401  (mapper)
from app.main import app

pytestmark = pytest.mark.integration

_EMBED_URL = "https://api.openai.com/v1/embeddings"


# ---------------------------------------------------------------------------
# Deterministic fake OpenAI
# ---------------------------------------------------------------------------
def _unit(i: int) -> list[float]:
    v = [0.0] * EMBEDDING_DIM
    v[i] = 1.0
    return v


def _vector_for(text: str) -> list[float]:
    t = text.lower()
    if any(k in t for k in ("cat", "felin", "kitten", "gato")):
        return _unit(0)
    if any(k in t for k in ("dog", "perro", "puppy")):
        return _unit(1)
    return _unit(2)


def _embed_side_effect(request: httpx.Request) -> httpx.Response:
    texts = json.loads(request.content)["input"]
    return httpx.Response(
        200, json={"data": [{"embedding": _vector_for(text)} for text in texts]}
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def enable_embeddings() -> AsyncIterator[None]:
    s = get_settings()
    old_key, old_base = s.openai_api_key, s.openai_base_url
    s.openai_api_key = "sk-test"
    s.openai_base_url = "https://api.openai.com"
    try:
        yield
    finally:
        s.openai_api_key, s.openai_base_url = old_key, old_base


@pytest.fixture
def disable_embeddings() -> AsyncIterator[None]:
    s = get_settings()
    old_key = s.openai_api_key
    s.openai_api_key = ""
    try:
        yield
    finally:
        s.openai_api_key = old_key


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------
async def _seed_account(db_session, suffix: str):
    return await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email=f"admin{suffix}@emb.example.com",
            account_name=f"Emb{suffix}",
            user_full_name=f"Admin{suffix}",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()


async def _admin_headers(db_session, owner) -> dict[str, str]:
    headers, new_tokens = create_new_auth_token(
        user_tokens=owner.user.tokens, uid=owner.user.uid
    )
    owner.user.tokens = new_tokens
    db_session.add(owner.user)
    await db_session.flush()
    return headers.as_response_headers()


async def _seed_portal(db_session, owner, suffix: str) -> Portal:
    portal = Portal(
        account_id=owner.account.id, name="Help", slug=f"help{suffix}"
    )
    db_session.add(portal)
    await db_session.flush()
    await db_session.refresh(portal)
    return portal


async def _seed_article(
    db_session, owner, portal, *, title, content, slug, embed_dim=None
) -> Article:
    art = Article(
        account_id=owner.account.id,
        portal_id=portal.id,
        title=title,
        content=content,
        slug=slug,
        status=ARTICLE_STATUS_PUBLISHED,
        locale="en",
    )
    db_session.add(art)
    await db_session.flush()
    await db_session.refresh(art)
    if embed_dim is not None:
        db_session.add(
            ArticleEmbedding(
                article_id=art.id, term=title, embedding=_unit(embed_dim)
            )
        )
        await db_session.flush()
    return art


async def _embeddings_for(db_session, article_id) -> list[ArticleEmbedding]:
    from sqlmodel import select

    return list(
        (
            await db_session.exec(
                select(ArticleEmbedding).where(
                    ArticleEmbedding.article_id == article_id
                )
            )
        ).all()
    )


# ---------------------------------------------------------------------------
# reindex_article
# ---------------------------------------------------------------------------
@respx.mock
async def test_reindex_stores_one_vector_per_section(
    db_session, enable_embeddings
):
    # The only OpenAI call: any other one fails the test.
    route = respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-rc")
    portal = await _seed_portal(db_session, owner, "-rc")
    art = await _seed_article(
        db_session, owner, portal, title="Pets",
        content="Welcome.\n\n## Cats\n\nThey sleep.\n\n## Dogs\n\nThey bark.",
        slug="pets-rc",
    )
    art.description = "Living with animals"

    assert await reindex_article(db_session, article_id=art.id) == 3

    rows = {r.term: r for r in await _embeddings_for(db_session, art.id)}
    assert set(rows) == {
        "Pets\n\nLiving with animals\n\nWelcome.",
        "Pets\n\n## Cats\n\nThey sleep.",
        "Pets\n\n## Dogs\n\nThey bark.",
    }
    # Each vector sits next to the text it stands for.
    assert list(rows["Pets\n\n## Dogs\n\nThey bark."].embedding) == _unit(1)
    assert route.call_count == 1


@respx.mock
async def test_reindex_indexes_the_title_of_an_article_without_text(
    db_session, enable_embeddings
):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-rt")
    portal = await _seed_portal(db_session, owner, "-rt")
    art = await _seed_article(
        db_session, owner, portal, title="Cats", content=None, slug="cats-rt"
    )
    assert await reindex_article(db_session, article_id=art.id) == 1
    assert [r.term for r in await _embeddings_for(db_session, art.id)] == ["Cats"]


@respx.mock
async def test_reindex_bounds_what_a_huge_article_sends(
    db_session, enable_embeddings
):
    # An image pasted as text, say: one endless line.
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-rh")
    portal = await _seed_portal(db_session, owner, "-rh")
    art = await _seed_article(
        db_session, owner, portal, title="Cats", content="x" * 1_000_000,
        slug="cats-rh",
    )
    assert await reindex_article(db_session, article_id=art.id) == _MAX_SECTIONS


@respx.mock
async def test_reindex_replaces_previous_embeddings(
    db_session, enable_embeddings
):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-rr")
    portal = await _seed_portal(db_session, owner, "-rr")
    art = await _seed_article(
        db_session, owner, portal, title="Dogs", content="about dogs",
        slug="dogs-rr", embed_dim=2,  # a stale pre-existing embedding
    )
    assert len(await _embeddings_for(db_session, art.id)) == 1

    await reindex_article(db_session, article_id=art.id)

    rows = await _embeddings_for(db_session, art.id)
    assert [r.term for r in rows] == ["Dogs\n\nabout dogs"]  # stale one gone


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, json={"data": []}),  # fewer vectors than texts
    ],
)
@respx.mock
async def test_reindex_keeps_the_old_rows_when_openai_fails(
    db_session, enable_embeddings, response
):
    respx.post(_EMBED_URL).mock(return_value=response)
    owner = await _seed_account(db_session, "-rk")
    portal = await _seed_portal(db_session, owner, "-rk")
    art = await _seed_article(
        db_session, owner, portal, title="Dogs", content="about dogs",
        slug="dogs-rk", embed_dim=1,
    )
    assert await reindex_article(db_session, article_id=art.id) == 0
    assert [r.term for r in await _embeddings_for(db_session, art.id)] == ["Dogs"]


def test_sections_lose_no_text_and_never_get_too_long():
    long_line = "palabra " * 200
    body = f"Intro\n\n# Uno\n{long_line}\n## Dos\n" + "- un paso\n" * 120
    sections = _sections(body)
    assert "".join("".join(sections).split()) == "".join(body.split())
    assert max(len(s) for s in sections) <= _SECTION_CHARS
    assert sections[0] == "Intro"
    assert [s.splitlines()[0] for s in sections if s.startswith("#")] == ["# Uno", "## Dos"]
    # Paragraphs that fit together stay together.
    assert _sections("Uno.\n\nDos.") == ["Uno.\n\nDos."]
    assert _sections(" \n ") == []


async def test_reindex_noop_when_disabled(db_session, disable_embeddings):
    owner = await _seed_account(db_session, "-nd")
    portal = await _seed_portal(db_session, owner, "-nd")
    art = await _seed_article(
        db_session, owner, portal, title="Cats", content="x", slug="cats-nd"
    )
    # No respx routes — a call to OpenAI would raise; the gate must short out.
    assert await reindex_article(db_session, article_id=art.id) == 0
    assert await _embeddings_for(db_session, art.id) == []


async def test_create_article_enqueues_reindex(
    db_session, monkeypatch, enable_embeddings
):
    calls: list[int] = []

    async def _spy(article_id: int) -> None:
        calls.append(article_id)

    monkeypatch.setattr(
        "app.domains.portals.service.enqueue_reindex_article", _spy
    )
    owner = await _seed_account(db_session, "-enq")
    portal = await _seed_portal(db_session, owner, "-enq")
    art = await create_article(
        db_session,
        account_id=owner.account.id,
        portal=portal,
        author_id=None,
        payload={"title": "Hola", "content": "contenido", "slug": "hola-enq"},
    )
    assert calls == [art.id]


async def test_update_article_reindexes_only_when_its_text_changes(
    db_session, monkeypatch, enable_embeddings
):
    calls: list[int] = []

    async def _spy(article_id: int) -> None:
        calls.append(article_id)

    monkeypatch.setattr(
        "app.domains.portals.service.enqueue_reindex_article", _spy
    )
    owner = await _seed_account(db_session, "-upd")
    portal = await _seed_portal(db_session, owner, "-upd")
    art = await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-upd"
    )
    await update_article(
        db_session, article=art, payload={"status": "archived", "position": 3}
    )
    assert calls == []
    for field in ("title", "description", "content"):
        await update_article(db_session, article=art, payload={field: "nuevo"})
    assert calls == [art.id] * 3


# ---------------------------------------------------------------------------
# vector_search
# ---------------------------------------------------------------------------
@respx.mock
async def test_vector_search_ranks_nearest_first(db_session, enable_embeddings):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-vs")
    portal = await _seed_portal(db_session, owner, "-vs")
    cat = await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-vs",
        embed_dim=0,
    )
    dog = await _seed_article(
        db_session, owner, portal, title="Dogs", content="d", slug="dogs-vs",
        embed_dim=1,
    )

    hits = await vector_search(
        db_session, portal_id=portal.id, query="kitten care"
    )
    # There is no distance threshold, so both come back; the cat article
    # must rank first for a cat query.
    assert hits[0].id == cat.id
    assert dog.id in [a.id for a in hits]


@respx.mock
async def test_vector_search_scopes_to_portal(db_session, enable_embeddings):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-vp")
    portal_a = await _seed_portal(db_session, owner, "-vp-a")
    portal_b = await _seed_portal(db_session, owner, "-vp-b")
    await _seed_article(
        db_session, owner, portal_b, title="Cats", content="c",
        slug="cats-vp", embed_dim=0,
    )
    # Portal A has no cat article — a cat query returns nothing there.
    hits = await vector_search(
        db_session, portal_id=portal_a.id, query="kitten"
    )
    assert hits == []


@respx.mock
async def test_vector_search_a_long_article_does_not_push_out_the_others(
    db_session, enable_embeddings
):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-vl")
    portal = await _seed_portal(db_session, owner, "-vl")
    cat = await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-vl"
    )
    for n in range(120):
        db_session.add(
            ArticleEmbedding(article_id=cat.id, term=f"part {n}", embedding=_unit(0))
        )
    dog = await _seed_article(
        db_session, owner, portal, title="Dogs", content="d", slug="dogs-vl",
        embed_dim=1,
    )
    hits = await vector_search(db_session, portal_id=portal.id, query="kitten")
    assert [a.id for a in hits] == [cat.id, dog.id]
    assert len(await vector_search(db_session, portal_id=portal.id, query="kitten", limit=1)) == 1


@respx.mock
async def test_vector_search_honours_locale_category_and_status(
    db_session, enable_embeddings
):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-vf")
    portal = await _seed_portal(db_session, owner, "-vf")
    category = Category(
        account_id=owner.account.id, portal_id=portal.id, name="Care", slug="care"
    )
    db_session.add(category)
    await db_session.flush()
    arts = {}
    for name in ("plain", "spanish", "categorised", "draft"):
        arts[name] = await _seed_article(
            db_session, owner, portal, title=name, content="cat",
            slug=f"{name}-vf", embed_dim=0,
        )
    arts["spanish"].locale = "es"
    arts["categorised"].category_id = category.id
    arts["draft"].status = 0
    await db_session.flush()

    async def names(**filters) -> set[str]:
        hits = await vector_search(
            db_session, portal_id=portal.id, query="kitten", **filters
        )
        return {a.title for a in hits}

    assert await names() == {"plain", "spanish", "categorised"}
    assert await names(locale="es") == {"spanish"}
    assert await names(category_slug="care") == {"categorised"}
    assert await names(category_slug="care", locale="es") == set()
    assert await names(status=0) == {"draft"}


async def test_vector_search_without_indexed_articles_calls_nobody(
    db_session, enable_embeddings
):
    owner = await _seed_account(db_session, "-vn")
    portal = await _seed_portal(db_session, owner, "-vn")
    await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-vn"
    )
    # No respx: asking OpenAI for the query's vector would raise.
    with respx.mock:
        assert await vector_search(db_session, portal_id=portal.id, query="kitten") == []


# ---------------------------------------------------------------------------
# Public endpoint wiring
# ---------------------------------------------------------------------------
@respx.mock
async def test_public_search_is_semantic_when_enabled(
    client, db_session, enable_embeddings
):
    respx.post(_EMBED_URL).mock(side_effect=_embed_side_effect)
    owner = await _seed_account(db_session, "-ps")
    portal = await _seed_portal(db_session, owner, "-ps")
    await _seed_article(
        db_session, owner, portal, title="Cats", content="feline stuff",
        slug="cats-ps", embed_dim=0,
    )
    await _seed_article(
        db_session, owner, portal, title="Dogs", content="canine stuff",
        slug="dogs-ps", embed_dim=1,
    )

    # "kitten" matches no article via ILIKE, so a non-empty result proves
    # the semantic path ran; the cat article ranks first.
    resp = await client.get(f"/hc/{portal.slug}/articles?query=kitten")
    assert resp.status_code == 200, resp.text
    slugs = [a["slug"] for a in resp.json()]
    assert slugs and slugs[0] == "cats-ps"


@respx.mock
async def test_public_search_falls_back_to_ilike_on_llm_error(
    client, db_session, enable_embeddings
):
    # Embeddings endpoint errors → vector_search raises → ILIKE fallback.
    respx.post(_EMBED_URL).mock(return_value=httpx.Response(500))
    owner = await _seed_account(db_session, "-fb")
    portal = await _seed_portal(db_session, owner, "-fb")
    await _seed_article(
        db_session, owner, portal, title="Cats", content="feline stuff",
        slug="cats-fb", embed_dim=0,
    )

    # "Cats" DOES match ILIKE → the fallback returns it even though OpenAI died.
    resp = await client.get(f"/hc/{portal.slug}/articles?query=Cats")
    assert resp.status_code == 200, resp.text
    assert [a["slug"] for a in resp.json()] == ["cats-fb"]


async def test_public_search_uses_ilike_when_disabled(
    client, db_session, disable_embeddings
):
    owner = await _seed_account(db_session, "-di")
    portal = await _seed_portal(db_session, owner, "-di")
    await _seed_article(
        db_session, owner, portal, title="Cats", content="x", slug="cats-di"
    )
    # No respx — with the feature off, no OpenAI call may happen.
    resp = await client.get(f"/hc/{portal.slug}/articles?query=Cats")
    assert resp.status_code == 200, resp.text
    assert [a["slug"] for a in resp.json()] == ["cats-di"]


# ---------------------------------------------------------------------------
# Bulk reindex (admin)
# ---------------------------------------------------------------------------
@pytest.fixture
def fake_arq_pool(monkeypatch):
    """Replace ``arq.create_pool`` with a pool that just records enqueued
    jobs — lets us assert on the reindex fan-out without a live Redis."""
    jobs: list[tuple] = []

    class _FakePool:
        async def enqueue_job(self, name, *args):
            jobs.append((name, args))

        async def aclose(self):
            pass

    async def _create_pool(_settings):
        return _FakePool()

    monkeypatch.setattr("arq.create_pool", _create_pool)
    return jobs


async def test_enqueue_reindex_portal_fans_out_per_article(
    db_session, enable_embeddings, fake_arq_pool
):
    owner = await _seed_account(db_session, "-rp")
    portal = await _seed_portal(db_session, owner, "-rp")
    cat = await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-rp"
    )
    dog = await _seed_article(
        db_session, owner, portal, title="Dogs", content="d", slug="dogs-rp"
    )

    count = await enqueue_reindex_portal(db_session, portal_id=portal.id)
    assert count == 2
    assert [j[0] for j in fake_arq_pool] == [
        "reindex_article_task",
        "reindex_article_task",
    ]
    assert {j[1][0] for j in fake_arq_pool} == {cat.id, dog.id}


async def test_reindex_endpoint_enqueues_all(
    client, db_session, enable_embeddings, fake_arq_pool
):
    owner = await _seed_account(db_session, "-re")
    headers = await _admin_headers(db_session, owner)
    portal = await _seed_portal(db_session, owner, "-re")
    await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-re"
    )
    await _seed_article(
        db_session, owner, portal, title="Dogs", content="d", slug="dogs-re"
    )

    resp = await client.post(
        f"/api/v1/accounts/{owner.account.id}/portals/{portal.slug}/reindex",
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"enqueued": 2}
    assert len(fake_arq_pool) == 2


async def test_reindex_endpoint_requires_admin(client, db_session):
    """An agent (non-admin) member gets 401."""
    owner = await _seed_account(db_session, "-ra")
    portal = await _seed_portal(db_session, owner, "-ra")
    agent = await AccountBuilder(
        db_session,
        AccountBuilderParams(
            email="agent-ra@emb.example.com",
            account_name="SideRA",
            user_full_name="Agent RA",
            user_password="Password123!",
            confirmed=True,
        ),
    ).perform()
    from app.domains.users.models import ACCOUNT_USER_ROLE_AGENT, AccountUser

    db_session.add(
        AccountUser(
            account_id=owner.account.id,
            user_id=agent.user.id,
            role=ACCOUNT_USER_ROLE_AGENT,
        )
    )
    await db_session.flush()
    headers = await _admin_headers(db_session, agent)

    resp = await client.post(
        f"/api/v1/accounts/{owner.account.id}/portals/{portal.slug}/reindex",
        headers=headers,
    )
    assert resp.status_code == 401, resp.text


async def test_reindex_portal_noop_when_disabled(
    db_session, disable_embeddings
):
    owner = await _seed_account(db_session, "-rd")
    portal = await _seed_portal(db_session, owner, "-rd")
    await _seed_article(
        db_session, owner, portal, title="Cats", content="c", slug="cats-rd"
    )
    # Feature off → no fan-out, count 0 (no Redis touched).
    assert await enqueue_reindex_portal(db_session, portal_id=portal.id) == 0
