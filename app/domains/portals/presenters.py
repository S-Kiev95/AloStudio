"""Wire-shape presenters for Portal / Category / Article."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from app.core.storage import stored_key, url_version
from app.domains.portals.models import (
    Article,
    Category,
    Portal,
    article_status_to_str,
)


def _logo_url(portal: Portal, link: str) -> str | None:
    """``link`` for a logo kept in our object store, which no browser
    reaches; an address from elsewhere stays as it is."""
    if not portal.logo or stored_key(portal.logo) is None:
        return portal.logo
    return f"/api/backend{link}"


def present_portal(portal: Portal) -> dict[str, Any]:
    """For the account: ``logo`` is what is saved, and ``logo_url`` what a
    browser with a session shows."""
    blob = quote(portal.logo or "", safe="")
    return {
        "id": portal.id,
        "account_id": portal.account_id,
        "name": portal.name,
        "slug": portal.slug,
        "custom_domain": portal.custom_domain,
        "color": portal.color,
        "homepage_link": portal.homepage_link,
        "page_title": portal.page_title,
        "header_text": portal.header_text,
        "logo": portal.logo,
        "logo_url": _logo_url(
            portal, f"/api/v1/accounts/{portal.account_id}/uploads/blob?url={blob}"
        ),
        "config": portal.config or {},
        "archived": portal.archived,
    }


def present_public_portal(portal: Portal) -> dict[str, Any]:
    """For anybody: ``GET /hc/<slug>/logo``, and not where it is kept."""
    logo = _logo_url(portal, f"/hc/{portal.slug}/logo?v={url_version(portal.logo or '')}")
    return {**present_portal(portal), "logo": logo, "logo_url": logo}


def present_category(category: Category) -> dict[str, Any]:
    return {
        "id": category.id,
        "account_id": category.account_id,
        "portal_id": category.portal_id,
        "name": category.name,
        "description": category.description,
        "position": category.position,
        "locale": category.locale,
        "slug": category.slug,
        "icon": category.icon,
        "parent_category_id": category.parent_category_id,
        "associated_category_id": category.associated_category_id,
    }


def present_article(article: Article) -> dict[str, Any]:
    return {
        "id": article.id,
        "account_id": article.account_id,
        "portal_id": article.portal_id,
        "category_id": article.category_id,
        "title": article.title,
        "description": article.description,
        "content": article.content,
        "status": article_status_to_str(article.status),
        "views": article.views,
        "author_id": article.author_id,
        "slug": article.slug,
        "locale": article.locale,
        "position": article.position,
        "meta": article.meta or {},
    }


__all__ = [
    "present_article",
    "present_category",
    "present_portal",
    "present_public_portal",
]
