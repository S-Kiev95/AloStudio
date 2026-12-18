"""The app's data graph (F12): nodes and relations read straight from the
tables, no copy to keep in sync.

A node is ``"<kind>:<id>"``. A relation joins two kinds through one SQL
query that yields ``(l, r)`` pairs; walking the graph is running those
queries for the ids found so far (breadth first, depth 1 or 2). Postgres 16
has no graph syntax, and two hops with a cap don't need ``WITH RECURSIVE``.

Visibility is the inbox's: a ``viewer`` that isn't an administrator only
reaches conversations of inboxes (or teams) they belong to, the same rule
as the conversation list. ``viewer=None`` sees the whole account.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlmodel.ext.asyncio.session import AsyncSession

KINDS = (
    "contact",
    "conversation",
    "product",
    "campaign",
    "ad",
    "agent",
    "opportunity",
    "appointment",
    "company",
    "label",
    "post",
)
# Ads are Meta's ids (text); everything else is ours (bigint).
TEXT_KINDS = frozenset({"ad"})

MAX_NODES = 150
PER_QUERY = 60
MAX_CONTACTS = 200

# Only conversations of the viewer's inboxes or teams. ``c`` is the
# conversation in every query that uses it.
_SCOPE = (
    " AND (c.inbox_id IN (SELECT inbox_id FROM inbox_members WHERE user_id = :viewer)"
    " OR c.team_id IN (SELECT team_id FROM team_members WHERE user_id = :viewer))"
)

# Products shown in a chat (WhatsApp or Instagram) or ordered by the contact.
_PRODUCT_ITEMS = """
SELECT m.conversation_id AS l, (i->>'id')::bigint AS r
FROM messages m
JOIN conversations c ON c.id = m.conversation_id
CROSS JOIN LATERAL jsonb_array_elements(COALESCE(
    m.content_attributes::jsonb->'whatsapp_products'->'items',
    m.content_attributes::jsonb->'instagram_products'->'items',
    '[]'::jsonb)) AS i
WHERE m.account_id = :a AND c.account_id = :a AND (i->>'id') ~ '^[0-9]+$' {scope}
UNION
SELECT m.conversation_id AS l, (i->>'product_id')::bigint AS r
FROM messages m
JOIN conversations c ON c.id = m.conversation_id
CROSS JOIN LATERAL jsonb_array_elements(COALESCE(
    m.content_attributes::jsonb->'whatsapp_order'->'items', '[]'::jsonb)) AS i
WHERE m.account_id = :a AND c.account_id = :a AND (i->>'product_id') ~ '^[0-9]+$' {scope}
"""


@dataclass(frozen=True)
class Relation:
    left: str
    right: str
    name: str
    sql: str
    scoped: bool = False  # goes through a conversation (``c``)


RELATIONS: tuple[Relation, ...] = (
    Relation(
        "contact", "conversation", "conversation",
        "SELECT c.contact_id AS l, c.id AS r FROM conversations c WHERE c.account_id = :a {scope}",
        scoped=True,
    ),
    Relation(
        "conversation", "agent", "assigned_to",
        "SELECT c.id AS l, c.assignee_id AS r FROM conversations c"
        " WHERE c.account_id = :a AND c.assignee_id IS NOT NULL {scope}",
        scoped=True,
    ),
    Relation(
        "conversation", "campaign", "from_campaign",
        "SELECT c.id AS l, c.campaign_id AS r FROM conversations c"
        " WHERE c.account_id = :a AND c.campaign_id IS NOT NULL {scope}",
        scoped=True,
    ),
    Relation(
        "conversation", "ad", "from_ad",
        "SELECT c.id AS l, c.ad_id AS r FROM conversations c"
        " WHERE c.account_id = :a AND c.ad_id IS NOT NULL {scope}",
        scoped=True,
    ),
    Relation(
        "conversation", "label", "labeled",
        "SELECT cl.conversation_id AS l, cl.label_id AS r FROM conversation_labels cl"
        " JOIN conversations c ON c.id = cl.conversation_id WHERE c.account_id = :a {scope}",
        scoped=True,
    ),
    Relation("conversation", "product", "shown_product", _PRODUCT_ITEMS, scoped=True),
    Relation(
        "contact", "opportunity", "opportunity",
        "SELECT o.contact_id AS l, o.id AS r FROM crm_opportunities o"
        " WHERE o.account_id = :a AND o.contact_id IS NOT NULL",
    ),
    Relation(
        "opportunity", "product", "for_product",
        "SELECT o.id AS l, o.product_id AS r FROM crm_opportunities o"
        " WHERE o.account_id = :a AND o.product_id IS NOT NULL",
    ),
    Relation(
        "opportunity", "agent", "owned_by",
        "SELECT o.id AS l, o.owner_id AS r FROM crm_opportunities o"
        " WHERE o.account_id = :a AND o.owner_id IS NOT NULL",
    ),
    Relation(
        "contact", "appointment", "appointment",
        "SELECT ap.contact_id AS l, ap.id AS r FROM appointments ap WHERE ap.account_id = :a",
    ),
    Relation(
        "appointment", "product", "for_product",
        "SELECT ap.id AS l, ap.product_id AS r FROM appointments ap"
        " WHERE ap.account_id = :a AND ap.product_id IS NOT NULL",
    ),
    Relation(
        "contact", "company", "works_at",
        "SELECT ct.id AS l, ct.company_id AS r FROM contacts ct"
        " JOIN crm_companies co ON co.id = ct.company_id AND co.account_id = :a"
        " WHERE ct.account_id = :a",
    ),
    Relation(
        "contact", "ad", "came_from_ad",
        "SELECT ct.id AS l, ct.source_ad_id AS r FROM contacts ct"
        " WHERE ct.account_id = :a AND ct.source_ad_id IS NOT NULL",
    ),
    Relation(
        "product", "post", "tagged_in",
        "SELECT pp.product_id AS l, pp.post_id AS r FROM instagram_post_products pp"
        " JOIN instagram_posts p ON p.id = pp.post_id WHERE p.account_id = :a",
    ),
)

# One query per kind: id, label, detail (and, for conversations, the
# number the panel links with).
_NODES: dict[str, str] = {
    "contact": "SELECT id, name, COALESCE(phone_number, email, identifier) FROM contacts"
    " WHERE account_id = :a AND id = ANY(:ids)",
    "conversation": "SELECT c.id, '#' || c.display_id, i.name, c.display_id FROM conversations c"
    " JOIN inboxes i ON i.id = c.inbox_id WHERE c.account_id = :a AND c.id = ANY(:ids) {scope}",
    "product": "SELECT id, name, CASE WHEN price IS NULL THEN NULL"
    " ELSE trim(both ' ' from COALESCE(currency, '') || ' ' || price::text) END FROM products"
    " WHERE account_id = :a AND id = ANY(:ids)",
    "campaign": "SELECT id, title, NULL FROM campaigns WHERE account_id = :a AND id = ANY(:ids)",
    "ad": "SELECT ad_id, COALESCE(max(ad_headline), 'Anuncio ' || ad_id), NULL FROM conversations"
    " WHERE account_id = :a AND ad_id = ANY(:ids) GROUP BY ad_id"
    " UNION SELECT source_ad_id, 'Anuncio ' || source_ad_id, NULL FROM contacts"
    " WHERE account_id = :a AND source_ad_id = ANY(:ids)"
    " AND source_ad_id NOT IN (SELECT ad_id FROM conversations WHERE account_id = :a"
    " AND ad_id = ANY(:ids))",
    "agent": "SELECT u.id, u.name, u.email FROM users u JOIN account_users au"
    " ON au.user_id = u.id AND au.account_id = :a WHERE u.id = ANY(:ids)",
    "opportunity": "SELECT id, title, CASE WHEN value IS NULL THEN NULL"
    " ELSE trim(both ' ' from COALESCE(currency, '') || ' ' || value::text) END"
    " FROM crm_opportunities WHERE account_id = :a AND id = ANY(:ids)",
    "appointment": "SELECT id, title, to_char(starts_at, 'YYYY-MM-DD HH24:MI') FROM appointments"
    " WHERE account_id = :a AND id = ANY(:ids)",
    "company": "SELECT id, name, NULL FROM crm_companies WHERE account_id = :a AND id = ANY(:ids)",
    "label": "SELECT id, title, NULL FROM labels WHERE account_id = :a AND id = ANY(:ids)",
    "post": "SELECT id, COALESCE(left(caption, 60), 'Publicación ' || id), ig_permalink"
    " FROM instagram_posts WHERE account_id = :a AND id = ANY(:ids)",
}


class GraphError(ValueError):
    """Unknown kind or a node the caller can't see."""


@dataclass
class Graph:
    nodes: dict[str, dict[str, Any]] = field(default_factory=dict)
    edges: set[tuple[str, str, str]] = field(default_factory=set)
    truncated: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "nodes": list(self.nodes.values()),
            "edges": [
                {"source": s, "target": t, "relation": r} for s, t, r in sorted(self.edges)
            ],
            "truncated": self.truncated,
        }


def node_key(kind: str, ident: Any) -> str:
    return f"{kind}:{ident}"


def _parse_id(kind: str, ident: Any) -> Any:
    if kind not in KINDS:
        raise GraphError(f"unknown kind {kind!r}; one of {', '.join(KINDS)}")
    if kind in TEXT_KINDS:
        value = str(ident).strip()
        if not value:
            raise GraphError("empty id")
        return value
    try:
        return int(ident)
    except (TypeError, ValueError) as exc:
        raise GraphError(f"{kind} ids are numbers") from exc


def _sql(template: str, viewer: int | None) -> str:
    return template.replace("{scope}", _SCOPE if viewer is not None else "")


async def _pairs(
    session: AsyncSession,
    relation: Relation,
    *,
    account_id: int,
    viewer: int | None,
    side: str,
    ids: list[Any],
    limit: int,
) -> list[tuple[Any, Any]]:
    inner = _sql(relation.sql, viewer if relation.scoped else None)
    stmt = text(f"SELECT DISTINCT l, r FROM ({inner}) x WHERE {side} = ANY(:ids) LIMIT :lim")
    params: dict[str, Any] = {"a": account_id, "ids": ids, "lim": limit}
    if relation.scoped and viewer is not None:
        params["viewer"] = viewer
    rows = (await session.exec(stmt.bindparams(**params))).all()  # type: ignore[call-overload]
    return [(row[0], row[1]) for row in rows if row[0] is not None and row[1] is not None]


async def _describe(
    session: AsyncSession, *, account_id: int, viewer: int | None, kind: str, ids: list[Any]
) -> dict[Any, dict[str, Any]]:
    if not ids:
        return {}
    params: dict[str, Any] = {"a": account_id, "ids": ids}
    if kind == "conversation" and viewer is not None:
        params["viewer"] = viewer
    stmt = text(_sql(_NODES[kind], viewer if kind == "conversation" else None))
    out: dict[Any, dict[str, Any]] = {}
    for row in (await session.exec(stmt.bindparams(**params))).all():  # type: ignore[call-overload]
        node: dict[str, Any] = {
            "id": node_key(kind, row[0]),
            "kind": kind,
            "ref": row[0],
            "label": row[1] or f"{kind} {row[0]}",
            "detail": row[2],
        }
        if kind == "conversation":
            node["display_id"] = row[3]
        out[row[0]] = node
    return out


async def neighbors(
    session: AsyncSession,
    *,
    account_id: int,
    viewer: int | None,
    kind: str,
    ident: Any,
    depth: int = 1,
    max_nodes: int = MAX_NODES,
) -> Graph:
    """The node and what is around it, up to ``depth`` (1 or 2) hops."""
    root_id = _parse_id(kind, ident)
    depth = max(1, min(int(depth), 2))
    root = await _describe(session, account_id=account_id, viewer=viewer, kind=kind, ids=[root_id])
    if root_id not in root:
        raise GraphError(f"{kind} {root_id} not found")
    graph = Graph()
    graph.nodes[node_key(kind, root_id)] = {**root[root_id], "root": True}
    frontier: dict[str, set[Any]] = {kind: {root_id}}
    for _ in range(depth):
        found: dict[str, set[Any]] = {}
        for relation in RELATIONS:
            for side, here, there in (("l", relation.left, relation.right), ("r", relation.right, relation.left)):
                ids = frontier.get(here)
                if not ids:
                    continue
                for l_id, r_id in await _pairs(
                    session, relation, account_id=account_id, viewer=viewer,
                    side=side, ids=sorted(ids, key=str), limit=PER_QUERY,
                ):
                    far = r_id if side == "l" else l_id
                    graph.edges.add(
                        (node_key(relation.left, l_id), node_key(relation.right, r_id), relation.name)
                    )
                    if node_key(there, far) not in graph.nodes:
                        found.setdefault(there, set()).add(far)
        # Name the new nodes; one that can't be seen (another inbox) drops out
        # with its edges.
        frontier = {}
        for there, ids in found.items():
            room = max_nodes - len(graph.nodes)
            if room <= 0:
                graph.truncated = True
                break
            picked = sorted(ids, key=str)
            if len(picked) > room:
                graph.truncated = True
                picked = picked[:room]
            described = await _describe(
                session, account_id=account_id, viewer=viewer, kind=there, ids=picked
            )
            for node in described.values():
                graph.nodes[node["id"]] = node
            frontier[there] = set(described)
    graph.edges = {e for e in graph.edges if e[0] in graph.nodes and e[1] in graph.nodes}
    return graph


# The kinds a contact is one hop from; the second hop of a search only goes
# back to contacts through these.
_TO_CONTACT = {r.right: r for r in RELATIONS if r.left == "contact"}


async def related_contacts(
    session: AsyncSession,
    *,
    account_id: int,
    viewer: int | None,
    criteria: list[tuple[str, Any]],
    limit: int = MAX_CONTACTS,
) -> list[dict[str, Any]]:
    """Contacts related (at most two hops) to every node in ``criteria``:
    «who asked about this course and came from this campaign»."""
    if not criteria:
        raise GraphError("give at least one product, campaign, ad, label, agent…")
    result: set[int] | None = None
    for kind, ident in criteria:
        root_id = _parse_id(kind, ident)
        contacts: set[int] = set()
        if kind == "contact":
            contacts.add(root_id)
        middle: dict[str, set[Any]] = {}
        for relation in RELATIONS:
            for side, here, there in (("l", relation.left, relation.right), ("r", relation.right, relation.left)):
                if here != kind:
                    continue
                for l_id, r_id in await _pairs(
                    session, relation, account_id=account_id, viewer=viewer,
                    side=side, ids=[root_id], limit=5000,
                ):
                    far = r_id if side == "l" else l_id
                    if there == "contact":
                        contacts.add(int(far))
                    elif there in _TO_CONTACT:
                        middle.setdefault(there, set()).add(far)
        for there, ids in middle.items():
            relation = _TO_CONTACT[there]
            for l_id, _ in await _pairs(
                session, relation, account_id=account_id, viewer=viewer,
                side="r", ids=sorted(ids, key=str), limit=5000,
            ):
                contacts.add(int(l_id))
        result = contacts if result is None else result & contacts
        if not result:
            return []
    picked = sorted(result or set())[:limit]
    described = await _describe(
        session, account_id=account_id, viewer=viewer, kind="contact", ids=picked
    )
    return [
        {"id": node["ref"], "name": node["label"], "detail": node["detail"]}
        for node in (described[i] for i in picked if i in described)
    ]


__all__ = [
    "KINDS",
    "RELATIONS",
    "Graph",
    "GraphError",
    "neighbors",
    "node_key",
    "related_contacts",
]
