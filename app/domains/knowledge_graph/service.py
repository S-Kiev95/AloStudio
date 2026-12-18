"""The knowledge graph (F12): pieces of the knowledge base ↔ products.

The way GraphRAG works, without a model: the search (words + meaning, F19)
finds the entry pieces; the graph adds what they are about — the products
they name, with their price — and the other pieces, of any document this
viewer may read, that name the same products («the Excel course» in the
price list also brings its requirements from the rules and its schedule).

Links are built in Postgres, by name and SKU (without the parenthesis,
accents and case; whole words), and kept up to date by the scheduler tick:
an account is relinked when its products or its ready documents change.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.domains.knowledge import service as ksvc
from app.domains.knowledge.models import STATUS_READY, KnowledgeChunk, KnowledgeDocument
from app.domains.knowledge_graph.models import KnowledgeLink, KnowledgeLinkState
from app.domains.products.models import Product

log = logging.getLogger(__name__)

# Shorter names ("Pan") would match too much.
MIN_TERM = 4
# Accounts relinked per tick; the rest wait for the next one.
ACCOUNTS_PER_TICK = 20
# What a search brings along.
MAX_PRODUCTS = 5
MAX_RELATED = 3
RELATED_CHARS = 700

_SIGNATURE = text(
    """
SELECT md5(
  COALESCE((SELECT string_agg(id || ':' || name || ':' || COALESCE(sku, ''), '|' ORDER BY id)
            FROM products WHERE account_id = :a), '')
  || '#' ||
  COALESCE((SELECT string_agg(id || ':' || COALESCE(processed_at::text, ''), '|' ORDER BY id)
            FROM knowledge_documents WHERE account_id = :a AND status = 'ready'), '')
)
"""
)

# A product's terms: its name without what's in parenthesis ("Curso de
# Excel (prueba)" → "curso de excel") and its SKU.
_RELINK = text(
    r"""
INSERT INTO knowledge_links (account_id, chunk_id, document_id, product_id, term)
SELECT DISTINCT ON (ch.id, p.id) ch.account_id, ch.id, ch.document_id, p.id, t.term
FROM products p
CROSS JOIN LATERAL (
    SELECT trim(regexp_replace(p.name, '\s*\([^)]*\)', '', 'g')) AS term
    UNION ALL SELECT trim(p.sku)
) AS t
JOIN knowledge_chunks ch ON ch.account_id = p.account_id
JOIN knowledge_documents d ON d.id = ch.document_id AND d.status = 'ready'
WHERE p.account_id = :a
  AND t.term IS NOT NULL AND length(t.term) >= :min_term
  AND alo_search_text(ch.content) LIKE '%' || alo_search_text(t.term) || '%'
  AND alo_search_text(ch.content) ~ (
        '(^|[^[:alnum:]])'
        || regexp_replace(alo_search_text(t.term), '([.^$*+?()\[\]{}|\\-])', '\\\1', 'g')
        || '($|[^[:alnum:]])')
ORDER BY ch.id, p.id, length(t.term) DESC
ON CONFLICT (chunk_id, product_id) DO NOTHING
"""
)


async def _signature(session: AsyncSession, account_id: int) -> str:
    row = (await session.exec(_SIGNATURE.bindparams(a=account_id))).first()  # type: ignore[call-overload]
    return str(row[0]) if row else hashlib.md5(b"").hexdigest()


async def relink_account(session: AsyncSession, account_id: int) -> int:
    """Rebuild the account's links; how many there are now."""
    await session.exec(  # type: ignore[call-overload]
        text("DELETE FROM knowledge_links WHERE account_id = :a").bindparams(a=account_id)
    )
    await session.exec(_RELINK.bindparams(a=account_id, min_term=MIN_TERM))  # type: ignore[call-overload]
    count = (
        await session.exec(  # type: ignore[call-overload]
            text("SELECT count(*) FROM knowledge_links WHERE account_id = :a").bindparams(
                a=account_id
            )
        )
    ).one()[0]
    state = await session.get(KnowledgeLinkState, account_id)
    signature = await _signature(session, account_id)
    if state is None:
        state = KnowledgeLinkState(account_id=account_id, signature=signature, linked_at=datetime.now(UTC))
    state.signature, state.linked_at = signature, datetime.now(UTC)
    session.add(state)
    await session.flush()
    return int(count)


async def relink_due(session: AsyncSession) -> int:
    """Run by the scheduler tick: relink the accounts whose products or ready
    documents changed since last time. How many accounts were relinked."""
    accounts = (
        await session.exec(
            select(KnowledgeDocument.account_id)
            .where(KnowledgeDocument.status == STATUS_READY)
            .distinct()
        )
    ).all()
    done = 0
    for account_id in accounts:
        if done >= ACCOUNTS_PER_TICK:
            break
        state = await session.get(KnowledgeLinkState, account_id)
        if state is not None and state.signature == await _signature(session, account_id):
            continue
        links = await relink_account(session, account_id)
        log.info("knowledge_graph.relinked account_id=%s links=%s", account_id, links)
        done += 1
    return done


async def expand(
    session: AsyncSession, viewer: ksvc.Viewer, chunk_ids: list[int]
) -> dict[str, Any]:
    """What the found pieces are about: the products they name and other
    pieces this viewer may read that name the same products."""
    if not chunk_ids:
        return {"products": [], "related": []}
    links = (
        await session.exec(
            select(KnowledgeLink.product_id).where(
                KnowledgeLink.account_id == viewer.account_id,
                col(KnowledgeLink.chunk_id).in_(chunk_ids),
            )
        )
    ).all()
    # The products the found pieces name most, first.
    counts: dict[int, int] = {}
    for product_id in links:
        counts[product_id] = counts.get(product_id, 0) + 1
    product_ids = sorted(counts, key=lambda p: -counts[p])[:MAX_PRODUCTS]
    if not product_ids:
        return {"products": [], "related": []}
    products = (
        await session.exec(
            select(Product).where(
                Product.account_id == viewer.account_id, col(Product.id).in_(product_ids)
            )
        )
    ).all()
    by_id = {p.id: p for p in products}
    visible = ksvc._base(viewer).where(col(KnowledgeChunk.id).not_in(chunk_ids))
    related_rows = (
        await session.exec(
            select(KnowledgeChunk, KnowledgeDocument, KnowledgeLink.product_id)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)  # type: ignore[arg-type]
            .join(KnowledgeLink, KnowledgeLink.chunk_id == KnowledgeChunk.id)  # type: ignore[arg-type]
            .where(
                col(KnowledgeLink.product_id).in_(product_ids),
                col(KnowledgeChunk.id).in_(visible.with_only_columns(KnowledgeChunk.id)),
            )
            .order_by(KnowledgeChunk.document_id, KnowledgeChunk.position)
            .limit(MAX_RELATED * 4)
        )
    ).all()
    related: list[dict[str, Any]] = []
    seen: set[int] = set()
    for chunk, doc, product_id in related_rows:
        if chunk.id in seen or len(related) >= MAX_RELATED:
            continue
        seen.add(chunk.id)  # type: ignore[arg-type]
        product = by_id.get(product_id)
        related.append(
            {
                "document": doc.title,
                "where": chunk.source,
                "about": product.name if product else None,
                "text": chunk.content[:RELATED_CHARS],
            }
        )
    return {
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "price": float(p.price) if p.price is not None else None,
                "currency": p.currency,
                "url": p.url,
            }
            for p in (by_id[i] for i in product_ids if i in by_id)
        ],
        "related": related,
    }


async def search_linked_for_model(
    session: AsyncSession, viewer: ksvc.Viewer, q: str, *, via: str
) -> dict[str, Any]:
    """``search_for_model`` plus the graph: the pieces found, the products
    they are about and other pieces about those products."""
    found = await ksvc.search(session, viewer, q, limit=ksvc.FOR_MODEL_RESULTS, via=via)
    if not found:
        return {"results": [], "note": "Los documentos del negocio no dicen nada sobre eso."}
    extra = await expand(session, viewer, [r["chunk_id"] for r in found])
    return {
        "results": [
            {
                "document": r["title"],
                "where": r["source"],
                "text": r["content"][: ksvc.FOR_MODEL_CHARS],
            }
            for r in found
        ],
        **extra,
    }


__all__ = ["expand", "relink_account", "relink_due", "search_linked_for_model"]
