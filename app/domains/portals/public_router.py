"""Public Help Center HTTP endpoints — no auth, slug-keyed.

Ported from:
  reference/chatwoot/app/controllers/public/api/v1/portals_controller.rb
  reference/chatwoot/app/controllers/public/api/v1/portals/articles_controller.rb
  reference/chatwoot/app/controllers/public/api/v1/portals/categories_controller.rb

Route map:

  * ``GET /hc/<slug>``                         — portal detail (404 if archived)
  * ``GET /hc/<slug>/logo``                    — its logo, and no other file
  * ``GET /hc/<slug>/articles[?locale=]``      — published articles only
  * ``GET /hc/<slug>/categories[?locale=]``    — categories listing

These are the JSON-returning endpoints the dashboard's Help Center
SPA + the contact-facing pages consume. The HTML rendering layer
(Rails ``layout 'portal'``) is out of scope — JSON only.

Auth: none. Archived portals 404. Only ``status=published`` articles
surface on the public side (drafts + archived stay hidden).
"""

from __future__ import annotations

import mimetypes
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlmodel import or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.embeddings import account_read_model, provider_enabled
from app.core.errors import ChatwootHTTPException
from app.core.llm import LlmError
from app.core.storage import serve_file, signed_read_url, stored_key
from app.domains.portals.embeddings import log_shadow_search, vector_search
from app.domains.portals.models import (
    ARTICLE_STATUS_PUBLISHED,
    Article,
    Category,
    Portal,
)
from app.domains.portals.presenters import (
    present_article,
    present_category,
    present_public_portal,
)

public_router = APIRouter(prefix="/hc", tags=["public-help-center"])


async def _resolve_portal(
    session: AsyncSession, slug: str
) -> Portal:
    """Find a portal by slug; 404 when missing OR archived (Rails'
    ``find_by!(slug:, archived: false)`` semantics)."""
    portal = (
        await session.exec(
            select(Portal).where(
                Portal.slug == slug, Portal.archived.is_(False)
            )
        )
    ).first()
    if portal is None:
        raise ChatwootHTTPException(
            status_code=404,
            detail={"error": "Resource could not be found"},
        )
    return portal


@public_router.get("/{slug}")
async def show_portal(
    slug: Annotated[str, Path()],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """``GET /hc/<slug>`` — the portal detail page payload."""
    portal = await _resolve_portal(session, slug)
    return present_public_portal(portal)


@public_router.get("/{slug}/logo")
async def show_logo(
    slug: Annotated[str, Path()],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """``GET /hc/<slug>/logo`` — the logo of a portal, which is where its
    ``logo`` links. An address from elsewhere is linked as it is, not fetched."""
    portal = await _resolve_portal(session, slug)
    logo = portal.logo or ""
    not_found = ChatwootHTTPException(
        status_code=404, detail={"error": "Resource could not be found"}
    )
    if stored_key(logo) is None:
        raise not_found
    try:
        response = await serve_file(
            signed_read_url(logo, account_id=portal.account_id),
            part=None,
            content_type=mimetypes.guess_type(logo)[0],
            # The link changes with the logo.
            cache="public, max-age=86400",
            only="image/",
        )
    except httpx.HTTPError as exc:
        raise not_found from exc
    # The connection goes back to the pool before the file is sent.
    await session.commit()
    return response


@public_router.get("/{slug}/articles")
async def index_articles(
    slug: Annotated[str, Path()],
    session: Annotated[AsyncSession, Depends(get_session)],
    locale: str | None = Query(None),
    category_slug: str | None = Query(None),
    query: str | None = Query(None),
) -> list[dict[str, Any]]:
    """Published articles for a portal, optionally filtered by locale,
    category slug, or a free-text ``query``. Drafts + archived articles
    never surface here.

    With an embedding model configured, ``query`` is searched by meaning
    (:func:`~app.domains.portals.embeddings.vector_search`).
    It falls back to an ILIKE over title/description/content
    (``Article.text_search``) when the feature is off, when the embedding
    call fails, or when nothing is indexed yet (no semantic hits) — so a
    portal whose articles predate indexing still returns results."""
    portal = await _resolve_portal(session, slug)

    read_model = (
        await account_read_model(session, portal.account_id)
        if query and query.strip()
        else None
    )
    if query and query.strip() and read_model and provider_enabled(read_model):
        try:
            hits = await vector_search(
                session,
                portal_id=portal.id,
                query=query.strip(),
                locale=locale,
                category_slug=category_slug,
                status=ARTICLE_STATUS_PUBLISHED,
                model=read_model,
            )
            await log_shadow_search(
                session,
                portal_id=portal.id,
                query=query.strip(),
                locale=locale,
                category_slug=category_slug,
                read_model=read_model,
                primary=hits,
            )
            if hits:
                return [present_article(a) for a in hits]
            # No semantic hits (e.g. nothing indexed yet) → try ILIKE.
        except LlmError:
            # Never fail a search on a flaky LLM — fall through to ILIKE.
            pass

    stmt = select(Article).where(
        Article.portal_id == portal.id,
        Article.status == ARTICLE_STATUS_PUBLISHED,
    )
    if locale is not None:
        stmt = stmt.where(Article.locale == locale)
    if category_slug is not None:
        # Join to filter by category slug.
        stmt = stmt.join(
            Category, Category.id == Article.category_id
        ).where(Category.slug == category_slug)
    if query and query.strip():
        needle = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Article.title.ilike(needle),
                Article.description.ilike(needle),
                Article.content.ilike(needle),
            )
        )
    stmt = stmt.order_by(Article.position.asc(), Article.id.desc())
    rows = list((await session.exec(stmt)).all())
    return [present_article(a) for a in rows]


@public_router.get("/{slug}/articles/{article_slug}")
async def show_article(
    slug: Annotated[str, Path()],
    article_slug: Annotated[str, Path()],
    session: Annotated[AsyncSession, Depends(get_session)],
    locale: str | None = Query(None),
) -> dict[str, Any]:
    """``GET /hc/<slug>/articles/<article_slug>`` — single published article.

    404 when the portal is archived, the article is missing, or it is
    not published (drafts + archived articles never surface). When
    ``locale`` is supplied it scopes the lookup to that locale —
    Chatwoot allows the same article_slug in multiple locales.
    """
    portal = await _resolve_portal(session, slug)
    stmt = select(Article).where(
        Article.portal_id == portal.id,
        Article.slug == article_slug,
        Article.status == ARTICLE_STATUS_PUBLISHED,
    )
    if locale is not None:
        stmt = stmt.where(Article.locale == locale)
    article = (await session.exec(stmt)).first()
    if article is None:
        raise ChatwootHTTPException(
            status_code=404,
            detail={"error": "Resource could not be found"},
        )
    return present_article(article)


@public_router.get("/{slug}/categories")
async def index_categories(
    slug: Annotated[str, Path()],
    session: Annotated[AsyncSession, Depends(get_session)],
    locale: str | None = Query(None),
) -> list[dict[str, Any]]:
    """Categories for a portal, optionally locale-filtered."""
    portal = await _resolve_portal(session, slug)
    stmt = select(Category).where(Category.portal_id == portal.id)
    if locale is not None:
        stmt = stmt.where(Category.locale == locale)
    stmt = stmt.order_by(Category.position.asc(), Category.id.asc())
    rows = list((await session.exec(stmt)).all())
    return [present_category(c) for c in rows]


__all__ = ["public_router"]
