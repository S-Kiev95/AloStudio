"""A flow as a graph: its blocks, what joins them and what each network takes.

Pure rules, without a database. A flow is::

    {
      "nodes": [{"id": "start", "kind": "start", "x": 0, "y": 0, "data": {...}}, ...],
      "edges": [{"from": "start", "port": "next", "to": "hello"}, ...],
      "notice": false,
      "locale": "es"
    }

One ``start`` says what begins it. Every other block leaves through named
exits (:func:`ports`), each joined to one block at most:

  * ``message``: a text or an image. Each reply button or option is an exit,
    named after its id, and the flow waits for one; without them it goes on
    through ``next``. A button with a link, ``url``, has no exit;
  * ``condition``: ``yes`` and ``no``;
  * ``wait`` and ``action``: ``next``.

With ``notice`` its first message says that nobody is writing it. ``locale``
is the language of that line, and of the little the system adds to what the
business wrote.

:func:`clean` keeps a draft readable whatever it is given; :func:`problems`
is what to fix before publishing it.

The shape of the graph follows fewchat's ``graph.ts`` (MIT, Copyright (c)
2026 Jason Cooperson; see NOTICE).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from app.core.i18n import normalize_locale
from app.core.words import fold, plain

START = "start"
MESSAGE = "message"
CONDITION = "condition"
WAIT = "wait"
ACTION = "action"

# What begins a flow.
ON_KEYWORD = "keyword"
ON_FIRST_MESSAGE = "first_message"
ON_ANY_MESSAGE = "any_message"
ON_COMMENT = "comment"
STARTS = (ON_KEYWORD, ON_FIRST_MESSAGE, ON_ANY_MESSAGE, ON_COMMENT)

# The post of a comment: these, or the id Instagram gives it.
POST_ANY = "any"
POST_NEXT = "next"

TEST_LABEL = "label"
TEST_STAGE = "stage"
TEST_WORDS = "words"
TEST_OPEN = "open"
TEST_FOLLOWS = "follows"
TESTS = (TEST_LABEL, TEST_STAGE, TEST_WORDS, TEST_OPEN, TEST_FOLLOWS)

DO_ADD_LABEL = "add_label"
DO_REMOVE_LABEL = "remove_label"
DO_SET_STAGE = "set_stage"
DO_ASSIGN_AGENT = "assign_agent"
DO_ASSIGN_TEAM = "assign_team"
DO_PRIVATE_NOTE = "private_note"
DO_OPPORTUNITY = "opportunity"
DO_HAND_TO_AI = "hand_to_ai"
DOES = (
    DO_ADD_LABEL,
    DO_REMOVE_LABEL,
    DO_SET_STAGE,
    DO_ASSIGN_AGENT,
    DO_ASSIGN_TEAM,
    DO_PRIVATE_NOTE,
    DO_OPPORTUNITY,
    DO_HAND_TO_AI,
)
_BY_ID = (DO_ASSIGN_AGENT, DO_ASSIGN_TEAM)
_NEEDS_NOTHING = (DO_OPPORTUNITY, DO_HAND_TO_AI)

NEXT = "next"
YES = "yes"
NO = "no"

NODES_MAX = 200
WORDS_MAX = 30
WORD_MAX = 60
PUBLIC_REPLIES_MAX = 10
TEXT_MAX = 5000
WAIT_MIN = 1
# Past 24 h without the customer writing nothing can be sent, so a wait ends
# before that.
WAIT_MAX = 23 * 60
# Kept free in every message of a flow that says it answers by itself.
NOTICE_ROOM = 40

_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_POST = re.compile(r"^[0-9]{1,32}$")
_PAYLOAD = re.compile(r"^flow:(\d{1,18}):([A-Za-z0-9_-]{1,32})$")

WHATSAPP = "whatsapp"
INSTAGRAM = "instagram"


@dataclass(frozen=True)
class Limits:
    """What a network takes in one message. How long the text can be depends
    on what goes with it."""

    text: int
    text_with_image: int
    text_with_options: int
    text_with_buttons: int
    buttons: int
    button_title: int
    options: int
    option_title: int
    # A button with a link next to others.
    links_mix: bool
    # An image above the options.
    options_with_image: bool


LIMITS: dict[str, Limits] = {
    WHATSAPP: Limits(
        text=4096,
        text_with_image=1024,
        text_with_options=1024,
        text_with_buttons=1024,
        buttons=3,
        button_title=20,
        options=10,
        option_title=24,
        links_mix=False,
        options_with_image=False,
    ),
    # Here the image goes on its own, before the text. The 1000 are bytes.
    INSTAGRAM: Limits(
        text=1000,
        text_with_image=1000,
        text_with_options=1000,
        text_with_buttons=640,
        buttons=3,
        button_title=20,
        options=13,
        option_title=20,
        links_mix=True,
        options_with_image=True,
    ),
}


# ---------------------------------------------------------------------------
# Reading any graph
# ---------------------------------------------------------------------------
def _text(value: Any, most: int = TEXT_MAX) -> str:
    # The database takes no NUL.
    return value.replace("\x00", "").strip()[:most] if isinstance(value, str) else ""


def _texts(value: Any, *, most: int, longest: int) -> list[str]:
    """Not empty and not repeated."""
    out: dict[str, str] = {}
    for item in value if isinstance(value, list) else []:
        text = _text(item, longest)
        if text:
            out.setdefault(fold(text), text)
    return list(out.values())[:most]


def _number(value: Any) -> int | float:
    ok = isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else 0


def _one_of(value: Any, known: tuple[str, ...]) -> str:
    return value if value in known else known[0]


def _items(value: Any, *, links: bool) -> list[dict[str, str]]:
    """Buttons or options, each with an id of its own."""
    out: list[dict[str, str]] = []
    for raw in (value if isinstance(value, list) else [])[:50]:
        if not isinstance(raw, dict):
            continue
        item_id = str(raw.get("id") or "")
        if not _ID.match(item_id) or item_id in (NEXT, *(i["id"] for i in out)):
            continue
        item = {"id": item_id, "title": _text(raw.get("title"), 200)}
        # An empty one is a link too: the one still to write.
        if links and isinstance(raw.get("url"), str):
            item["url"] = _text(raw["url"], 2000)
        out.append(item)
    return out


def _start(data: dict[str, Any]) -> dict[str, Any]:
    post = str(data.get("post") or "")
    return {
        "on": _one_of(data.get("on"), STARTS),
        "words": _texts(data.get("words"), most=WORDS_MAX, longest=WORD_MAX),
        "post": post if post in (POST_ANY, POST_NEXT) or _POST.match(post) else "",
        # Under the comment, one of these: the same one every time looks odd.
        "public_replies": _texts(data.get("public_replies"), most=PUBLIC_REPLIES_MAX, longest=1000),
    }


def _message(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "text": _text(data.get("text")),
        "image": _text(data.get("image"), 2000),
        "buttons": _items(data.get("buttons"), links=True),
        "options": _items(data.get("options"), links=False),
    }


def _condition(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "test": _one_of(data.get("test"), TESTS),
        "value": _text(data.get("value"), 255),
        "words": _texts(data.get("words"), most=WORDS_MAX, longest=WORD_MAX),
    }


def _wait(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "minutes": int(_number(data.get("minutes"))),
        # They wrote while it waited: no need to insist.
        "stop_if_writes": data.get("stop_if_writes") is True,
    }


def _action(data: dict[str, Any]) -> dict[str, Any]:
    do, value = _one_of(data.get("do"), DOES), data.get("value")
    if do in _BY_ID:
        row_id = int(_number(value))
        return {"do": do, "value": row_id if 0 < row_id < 2**63 else None}
    return {"do": do, "value": _text(value)}


_DATA: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    START: _start,
    MESSAGE: _message,
    CONDITION: _condition,
    WAIT: _wait,
    ACTION: _action,
}


def clean(raw: Any) -> dict[str, Any]:
    """The graph with only what this module knows: blocks of a known kind,
    one start, and one line per exit, between blocks that exist."""
    raw = raw if isinstance(raw, dict) else {}
    nodes: dict[str, dict[str, Any]] = {}
    for item in raw["nodes"][:NODES_MAX] if isinstance(raw.get("nodes"), list) else []:
        if not isinstance(item, dict):
            continue
        node_id, kind = str(item.get("id") or ""), item.get("kind")
        if kind not in _DATA or not _ID.match(node_id) or node_id in nodes:
            continue
        if kind == START and any(n["kind"] == START for n in nodes.values()):
            continue
        data = item.get("data")
        nodes[node_id] = {
            "id": node_id,
            "kind": kind,
            "x": _number(item.get("x")),
            "y": _number(item.get("y")),
            "data": _DATA[kind](data if isinstance(data, dict) else {}),
        }
    edges: dict[tuple[str, str], dict[str, str]] = {}
    for item in raw["edges"] if isinstance(raw.get("edges"), list) else []:
        if not isinstance(item, dict):
            continue
        source, port, to = (str(item.get(k) or "") for k in ("from", "port", "to"))
        if source not in nodes or to not in nodes or nodes[to]["kind"] == START:
            continue
        if port in ports(nodes[source]):
            edges.setdefault((source, port), {"from": source, "port": port, "to": to})
    return {
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "notice": raw.get("notice") is True,
        "locale": normalize_locale(raw.get("locale")),
    }


# ---------------------------------------------------------------------------
# Walking it
# ---------------------------------------------------------------------------
def find(graph: dict[str, Any], node_id: str | None) -> dict[str, Any] | None:
    return next((n for n in graph["nodes"] if n["id"] == node_id), None)


def start_of(graph: dict[str, Any]) -> dict[str, Any] | None:
    return next((n for n in graph["nodes"] if n["kind"] == START), None)


def answers(node: dict[str, Any]) -> list[dict[str, str]]:
    """The buttons and options that bring an answer back, in order."""
    if node["kind"] != MESSAGE:
        return []
    return [*(b for b in node["data"]["buttons"] if "url" not in b), *node["data"]["options"]]


def ports(node: dict[str, Any]) -> tuple[str, ...]:
    """The exits of a block."""
    if node["kind"] == CONDITION:
        return (YES, NO)
    if node["kind"] == ACTION and node["data"]["do"] == DO_HAND_TO_AI:
        return ()  # From there the AI answers.
    return tuple(a["id"] for a in answers(node)) or (NEXT,)


def after(graph: dict[str, Any], node_id: str, port: str) -> str | None:
    """The block an exit leads to."""
    return next(
        (e["to"] for e in graph["edges"] if e["from"] == node_id and e["port"] == port), None
    )


def reachable(graph: dict[str, Any]) -> list[dict[str, Any]]:
    """The blocks somebody can get to."""
    start = start_of(graph)
    if start is None:
        return []
    seen, left = {start["id"]}, [start["id"]]
    while left:
        source = left.pop()
        for edge in graph["edges"]:
            if edge["from"] == source and edge["to"] not in seen:
                seen.add(edge["to"])
                left.append(edge["to"])
    return [n for n in graph["nodes"] if n["id"] in seen]


def typed(node: dict[str, Any], text: str) -> str | None:
    """The button or option whose title somebody wrote instead of tapping
    it. Not every phone or computer shows them."""
    said = plain(text)
    return next((a["id"] for a in answers(node) if said and plain(a["title"]) == said), None)


def payload(step_id: int, port: str) -> str:
    """What a button carries, so its tap names the message it was in."""
    return f"flow:{step_id}:{port}"


def read_payload(value: Any) -> tuple[int, str] | None:
    match = _PAYLOAD.match(value) if isinstance(value, str) else None
    return (int(match.group(1)), match.group(2)) if match else None


# ---------------------------------------------------------------------------
# What to fix before publishing
# ---------------------------------------------------------------------------
def is_link(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def problems(graph: dict[str, Any], network: str) -> list[dict[str, Any]]:
    """Each one is ``{"node", "code"}`` and, when it is about a limit, its
    ``max``. Only of the blocks somebody can get to."""
    start = start_of(graph)
    if start is None:
        return [{"node": None, "code": "no_start"}]
    found: list[dict[str, Any]] = []

    def say(node: dict[str, Any], code: str, **more: Any) -> None:
        found.append({"node": node["id"], "code": code, **more})

    blocks = reachable(graph)
    _check_start(start, find(graph, after(graph, start["id"], NEXT)), network, say)
    for node in blocks:
        if node["kind"] == MESSAGE:
            _check_message(node, network, NOTICE_ROOM if graph["notice"] else 0, say)
        elif node["kind"] == CONDITION:
            _check_condition(node, network, say)
        elif node["kind"] == WAIT and not WAIT_MIN <= node["data"]["minutes"] <= WAIT_MAX:
            say(node, "bad_wait", max=WAIT_MAX)
        elif node["kind"] == ACTION:
            if node["data"]["do"] not in _NEEDS_NOTHING and not node["data"]["value"]:
                say(node, "missing_value")
    circle = _circle(graph, blocks)
    if circle is not None:
        say(circle, "circle")
    return found


_Say = Callable[..., None]


def _circle(graph: dict[str, Any], nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A block that comes back to itself without waiting for the customer:
    it would write to them over and over."""
    onward = {
        node["id"]: [e["to"] for e in graph["edges"] if e["from"] == node["id"]]
        for node in nodes
        if not answers(node)
    }
    # What leads nowhere, and then what leads only there, is in no circle.
    while ends := [n for n, to in onward.items() if not any(t in onward for t in to)]:
        for node_id in ends:
            del onward[node_id]
    if not onward:
        return None
    # From any of the others, walking on always ends up in one.
    here, seen = next(iter(onward)), set[str]()
    while here not in seen:
        seen.add(here)
        here = next(t for t in onward[here] if t in onward)
    return find(graph, here)


def _check_start(
    start: dict[str, Any], first: dict[str, Any] | None, network: str, say: _Say
) -> None:
    data = start["data"]
    if first is None:
        say(start, "leads_nowhere")
    if data["on"] == ON_KEYWORD and not data["words"]:
        say(start, "no_words")
    if data["on"] != ON_COMMENT:
        return
    if network != INSTAGRAM:
        say(start, "not_on_this_network")
        return
    if not data["post"]:
        say(start, "no_post")
    # Instagram takes one message for a comment, a text, and says who wrote
    # it only then: nothing to ask or to do before.
    if first is not None and (first["kind"] != MESSAGE or first["data"]["image"]):
        say(first, "comment_gets_a_text")


def _check_condition(node: dict[str, Any], network: str, say: _Say) -> None:
    data = node["data"]
    if data["test"] == TEST_FOLLOWS and network != INSTAGRAM:
        say(node, "not_on_this_network")
    if data["test"] in (TEST_LABEL, TEST_STAGE) and not data["value"]:
        say(node, "missing_value")
    if data["test"] == TEST_WORDS and not data["words"]:
        say(node, "no_words")


def _check_message(node: dict[str, Any], network: str, room: int, say: _Say) -> None:
    """``room``: characters the flow's own notice needs."""
    limits = LIMITS[network]
    text, image, buttons, options = (
        node["data"][k] for k in ("text", "image", "buttons", "options")
    )
    if not text and (buttons or options):
        say(node, "buttons_need_text")
    elif not text and not image:
        say(node, "empty_message")
    if buttons and options:
        say(node, "buttons_or_options")
    if options and image and not limits.options_with_image:
        say(node, "options_without_image")

    if buttons:
        most = limits.text_with_buttons
    elif options:
        most = limits.text_with_options
    else:
        most = limits.text_with_image if image else limits.text
    size = len(text.encode()) if network == INSTAGRAM and not buttons else len(text)
    if size > most - room:
        say(node, "text_too_long", max=most - room)

    for items, count, longest in (
        (buttons, limits.buttons, limits.button_title),
        (options, limits.options, limits.option_title),
    ):
        titles = [plain(i["title"]) for i in items]
        if len(items) > count:
            say(node, "too_many", max=count)
        if not all(titles):
            say(node, "no_title")
        elif len(set(titles)) < len(titles):
            say(node, "repeated_title")
        if any(len(i["title"]) > longest for i in items):
            say(node, "title_too_long", max=longest)

    links = [b["url"] for b in buttons if "url" in b]
    if not all(is_link(url) for url in links):
        say(node, "bad_link")
    if links and len(buttons) > 1 and not limits.links_mix:
        say(node, "link_goes_alone")
