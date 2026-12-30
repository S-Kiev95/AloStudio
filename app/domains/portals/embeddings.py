"""Help-Center search by meaning.

  * :func:`reindex_article` — cut the article into sections and store a
    vector per section. Runs in the worker (:func:`enqueue_reindex_article`
    → :func:`reindex_article_task`): saving never waits for OpenAI.
  * :func:`vector_search` — embed what the visitor typed and return the
    articles with the closest section.

With no OpenAI key the functions no-op and callers stay on plain text
(ILIKE).

A vector stands for one topic, so a long article needs several: with a
single one, the first result was right in 47 % of the questions answered in
the middle of a long article, against 91 % with one per section
(docs/experimentos/busqueda-articulos.md).

The local model (EmbeddingGemma 2, F9) indexes next to it: one
``model="gemma"`` row per article, embedding the whole article
(``title: … | text: …``) into ``embedding_gemma``. While both providers are
configured every reindex writes both; which one a search reads is decided
per account (:mod:`app.core.embeddings`).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.embeddings import (
    MODEL_GEMMA,
    MODEL_OPENAI,
    TASK_DOCUMENT,
    TASK_QUERY,
    any_provider_enabled,
    embed_gemma_one,
    gemma_enabled,
    provider_enabled,
)
from app.core.llm import (
    LlmError,
    embed_texts,
    embedding_search_enabled,
)
from app.domains.portals.models import (
    ARTICLE_STATUS_PUBLISHED,
    Article,
    ArticleEmbedding,
    Category,
    Portal,
)
from app.domains.usage.ai import ai_usage

log = logging.getLogger(__name__)

# What an article is found by: a change here means reindexing it.
INDEXED_FIELDS = ("title", "description", "content")

# Longest section, in characters. From 300 to 700 they find equally well and
# 1 000 is already worse.
_SECTION_CHARS = 500
# Some 100 000 characters: past that, an article is indexed by its beginning.
_MAX_SECTIONS = 200
_MAX_TITLE = 500

# Under the embeddings service's per-input limit (20 000).
_GEMMA_MAX_CHARS = 16_000
# The local model reads one article at a time (1.4 s in staging, up to 10 s on
# a small server) and «Reindexar búsqueda» asks for ten at once: in the usual
# 15 s the last ones were left out.
_GEMMA_SECONDS = 120.0


def _title_and_body(article: Article) -> tuple[str, str]:
    body = "\n\n".join(
        part.strip()
        for part in (article.description, article.content)
        if part and part.strip()
    )
    return (article.title or "").strip()[:_MAX_TITLE], body


def _sections(body: str) -> list[str]:
    """``body`` cut at every Markdown heading, and at a line break (or in the
    middle of a very long line) where a section gets too long."""
    sections = [""]
    for line in body.splitlines(keepends=True):
        for start in range(0, len(line), _SECTION_CHARS):
            piece = line[start : start + _SECTION_CHARS]
            too_long = len(sections[-1]) + len(piece) > _SECTION_CHARS
            if sections[-1].strip() and (line.startswith("#") or too_long):
                sections.append("")
            sections[-1] += piece
    return [section.strip() for section in sections if section.strip()]


async def reindex_article(session: AsyncSession, *, article_id: int) -> int:
    """Re-embed an article with every configured provider. Returns the
    count of rows written.

    Best-effort per provider: a failure logs and leaves that provider's
    *old* rows in place, and never stops the other provider.
    """
    written = 0
    if embedding_search_enabled():
        written += await _reindex_article_openai(session, article_id=article_id)
    if gemma_enabled():
        written += await reindex_article_gemma(session, article_id=article_id)
    return written


async def _replace_rows(
    session: AsyncSession,
    *,
    article_id: int,
    model: str,
    new_rows: list[ArticleEmbedding],
) -> None:
    existing = (
        await session.exec(
            select(ArticleEmbedding).where(
                ArticleEmbedding.article_id == article_id,
                ArticleEmbedding.model == model,
            )
        )
    ).all()
    for row in existing:
        await session.delete(row)
    for row in new_rows:
        session.add(row)
    await session.flush()


async def reindex_article_gemma(session: AsyncSession, *, article_id: int) -> int:
    """Embed the whole article with the local model (one row). Returns 1
    when written, 0 when off, gone, empty or failed (old row kept)."""
    if not gemma_enabled():
        return 0
    article = await session.get(Article, article_id)
    if article is None:
        return 0
    title, body = _title_and_body(article)
    try:
        # The model reads ~8k tokens and the service refuses more than 20k
        # characters; the start of an article is what describes it.
        vector = await embed_gemma_one(
            (body or title)[:_GEMMA_MAX_CHARS],
            task=TASK_DOCUMENT,
            title=title,
            seconds=_GEMMA_SECONDS,
        )
    except LlmError as exc:
        log.warning(
            "portals.embeddings.gemma_failed article_id=%s err=%s", article_id, exc
        )
        return 0
    if not vector:
        return 0
    await _replace_rows(
        session,
        article_id=article_id,
        model=MODEL_GEMMA,
        new_rows=[
            ArticleEmbedding(
                article_id=article_id,
                term=title or "(sin título)",
                model=MODEL_GEMMA,
                embedding_gemma=vector,
            )
        ],
    )
    return 1


async def _reindex_article_openai(session: AsyncSession, *, article_id: int) -> int:
    """A row per section, each embedded under the article's title: a section
    on its own often doesn't say what it is about. Returns the rows written,
    0 when the article is gone or OpenAI failed (old rows kept)."""
    article = await session.get(Article, article_id)
    if article is None:
        return 0
    title, body = _title_and_body(article)
    texts = [f"{title}\n\n{section}" for section in _sections(body)[:_MAX_SECTIONS]]
    texts = texts or [title]
    try:
        with ai_usage(session, article.account_id, "help_center"):
            vectors = await embed_texts(texts)
    except LlmError as exc:
        log.warning(
            "portals.embeddings.openai_failed article_id=%s err=%s", article_id, exc
        )
        return 0
    await _replace_rows(
        session,
        article_id=article_id,
        model=MODEL_OPENAI,
        new_rows=[
            ArticleEmbedding(
                article_id=article_id, term=text, model=MODEL_OPENAI, embedding=vector
            )
            for text, vector in zip(texts, vectors, strict=True)
        ],
    )
    return len(texts)


async def vector_search(
    session: AsyncSession,
    *,
    portal_id: int,
    query: str,
    locale: str | None = None,
    category_slug: str | None = None,
    status: int = ARTICLE_STATUS_PUBLISHED,
    limit: int = 5,
    model: str = MODEL_OPENAI,
) -> list[Article]:
    """Up to ``limit`` articles of the portal, the closest in meaning first.
    An article is as close as its closest section.

    Raises :class:`~app.core.llm.LlmError` when ``query`` can't be embedded:
    callers fall back to plain text.
    """
    column = col(
        ArticleEmbedding.embedding_gemma
        if model == MODEL_GEMMA
        else ArticleEmbedding.embedding
    )
    indexed = (
        select(Article)
        .join(ArticleEmbedding, col(ArticleEmbedding.article_id) == Article.id)
        .where(
            Article.portal_id == portal_id,
            Article.status == status,
            column.is_not(None),
        )
    )
    if locale is not None:
        indexed = indexed.where(Article.locale == locale)
    if category_slug is not None:
        indexed = indexed.join(
            Category, col(Category.id) == Article.category_id
        ).where(Category.slug == category_slug)

    # Nothing to compare with: don't pay for the query's vector.
    if not (await session.exec(select(indexed.exists()))).one():
        return []

    if model == MODEL_GEMMA:
        query_vector = await embed_gemma_one(query, task=TASK_QUERY)
    else:
        portal = await session.get(Portal, portal_id)
        with ai_usage(session, portal.account_id if portal else None, "help_center"):
            [query_vector] = await embed_texts([query])

    # Every section of the portal is compared. An index over the whole table
    # would look at the closest rows of every account and filter afterwards.
    closest = func.min(column.cosine_distance(query_vector))  # type: ignore[attr-defined]
    return list(
        (
            await session.exec(
                indexed.group_by(col(Article.id))
                .order_by(closest, col(Article.id))
                .limit(limit)
            )
        ).all()
    )


async def log_shadow_search(
    session: AsyncSession,
    *,
    portal_id: int,
    query: str,
    locale: str | None,
    category_slug: str | None,
    read_model: str,
    primary: list[Article],
) -> None:
    """Shadow mode: run the same search with the other model and log both
    result lists (article ids only — the query is a visitor's text and is
    not logged). Never changes what is returned and never raises."""
    other = MODEL_OPENAI if read_model == MODEL_GEMMA else MODEL_GEMMA
    if not get_settings().embedding_shadow or not provider_enabled(other):
        return
    try:
        shadow = await vector_search(
            session,
            portal_id=portal_id,
            query=query,
            locale=locale,
            category_slug=category_slug,
            model=other,
        )
    except Exception as exc:  # noqa: BLE001 - shadow mode must never affect the search
        log.warning("portals.search.shadow_failed portal_id=%s err=%s", portal_id, exc)
        return
    ids = {read_model: [a.id for a in primary], other: [a.id for a in shadow]}
    log.info(
        "portals.search.shadow portal_id=%s reading=%s openai=%s gemma=%s same_top1=%s",
        portal_id,
        read_model,
        ids[MODEL_OPENAI],
        ids[MODEL_GEMMA],
        ids[MODEL_OPENAI][:1] == ids[MODEL_GEMMA][:1],
    )


async def enqueue_reindex_article(article_id: int) -> None:
    """Best-effort enqueue of the reindex task — never raises (dev without
    a worker or Redis just skips indexing; search stays on ILIKE)."""
    if not any_provider_enabled():
        return
    from arq import create_pool
    from arq.connections import RedisSettings

    settings = get_settings()
    # Article save is interactive — don't let a momentarily-down Redis stall
    # it. Fail fast (arq's default is 5 retries with backoff ≈ 5s) and skip
    # indexing; search just stays on ILIKE until the next save.
    redis_settings = RedisSettings.from_dsn(settings.arq_redis_url)
    redis_settings.conn_retries = 1
    redis_settings.conn_retry_delay = 0
    try:
        pool = await create_pool(redis_settings)
        try:
            await pool.enqueue_job("reindex_article_task", article_id)
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "portals.embeddings.enqueue_failed article_id=%s err=%s",
            article_id,
            exc,
        )


async def enqueue_reindex_portal(
    session: AsyncSession, *, portal_id: int
) -> int:
    """Enqueue a reindex for every article in the portal. Returns the count
    enqueued (0 when the feature is off, the portal is empty, or Redis is
    unreachable). One pool for the whole batch."""
    if not any_provider_enabled():
        return 0
    ids = [
        i
        for i in (
            await session.exec(
                select(Article.id).where(Article.portal_id == portal_id)
            )
        ).all()
        if i is not None
    ]
    if not ids:
        return 0

    from arq import create_pool
    from arq.connections import RedisSettings

    settings = get_settings()
    redis_settings = RedisSettings.from_dsn(settings.arq_redis_url)
    redis_settings.conn_retries = 1
    redis_settings.conn_retry_delay = 0
    enqueued = 0
    try:
        pool = await create_pool(redis_settings)
        try:
            for article_id in ids:
                await pool.enqueue_job("reindex_article_task", article_id)
                enqueued += 1
        finally:
            await pool.aclose()
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "portals.embeddings.reindex_portal_failed portal_id=%s err=%s",
            portal_id,
            exc,
        )
    return enqueued


async def reindex_article_task(
    ctx: dict[str, Any], article_id: int
) -> dict[str, Any]:
    """ARQ task body — opens a session (reusing the worker engine on
    ``ctx``) and reindexes the article."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = ctx.get("engine")
    if engine is None:
        engine = create_async_engine(
            get_settings().database_url, pool_pre_ping=True
        )
    sessionmaker = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with sessionmaker() as session:
        written = await reindex_article(session, article_id=article_id)
        await session.commit()
    return {"article_id": article_id, "embeddings": written}


__all__ = [
    "INDEXED_FIELDS",
    "enqueue_reindex_article",
    "enqueue_reindex_portal",
    "log_shadow_search",
    "reindex_article",
    "reindex_article_gemma",
    "reindex_article_task",
    "vector_search",
]
