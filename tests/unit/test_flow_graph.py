"""F25 — a flow's graph: what it keeps, where each exit leads and what has
to be fixed before publishing it."""

from __future__ import annotations

from typing import Any

import pytest

from app.domains.flows import graph as g


def node(node_id: str, kind: str, **data: Any) -> dict[str, Any]:
    return {"id": node_id, "kind": kind, "data": data}


def line(source: str, to: str, port: str = "next") -> dict[str, str]:
    return {"from": source, "port": port, "to": to}


def flow(*nodes: dict[str, Any], edges: list[dict[str, str]], **more: Any) -> dict[str, Any]:
    return g.clean({"nodes": list(nodes), "edges": edges, **more})


HELLO = node("start", "start", on="keyword", words=["Hola"])


def with_message(network: str = g.WHATSAPP, *, notice: bool = False, **data: Any) -> list[str]:
    """The problems of a flow whose only block is that message."""
    graph = flow(HELLO, node("m", "message", **data), edges=[line("start", "m")], notice=notice)
    return [p["code"] for p in g.problems(graph, network)]


# ---------------------------------------------------------------------------
# Reading any graph
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw", [None, [], "x", {}, {"nodes": 3, "edges": "x"}, {"nodes": [None, 1]}]
)
def test_anything_reads_as_a_graph(raw):
    assert g.clean(raw) == {"nodes": [], "edges": [], "notice": False, "locale": "es"}


def test_keeps_only_what_it_knows():
    graph = flow(
        HELLO,
        node("start2", "start", on="any_message"),
        node("m", "message", text=" Hola ", buttons=[{"id": "si", "title": "Sí"}], extra="x"),
        node("m", "message", text="another with the same id"),
        node("bad id!", "message", text="x"),
        node("x", "explode"),
        node("w", "wait", minutes="ten"),
        edges=[
            line("start", "m"),
            line("start", "w"),  # One line per exit.
            line("m", "w", "si"),
            line("m", "w", "no"),  # It has no such button.
            line("m", "nowhere", "si"),
            line("w", "start"),  # Nothing leads back to the beginning.
        ],
    )
    assert [n["id"] for n in graph["nodes"]] == ["start", "m", "w"]
    assert graph["nodes"][1] == {
        "id": "m",
        "kind": "message",
        "x": 0,
        "y": 0,
        "data": {
            "text": "Hola",
            "image": "",
            "buttons": [{"id": "si", "title": "Sí"}],
            "options": [],
        },
    }
    assert graph["edges"] == [line("start", "m"), line("m", "w", "si")]
    # What it returns, it reads the same.
    assert g.clean(graph) == graph


def test_what_the_database_cannot_hold():
    graph = flow(
        HELLO,
        node("m", "message", text="Ho\x00la"),
        node("a", "action", do="assign_agent", value=1e300),
        node("b", "action", do="assign_team", value=-3),
        node("c", "action", do="assign_team", value=7),
        edges=[],
    )
    assert graph["nodes"][1]["data"]["text"] == "Hola"
    assert [n["data"]["value"] for n in graph["nodes"][2:]] == [None, None, 7]


def test_repeated_and_empty_words_count_once():
    graph = flow(node("start", "start", words=["Precio", " precio ", "", "PRECÍO", 3]), edges=[])
    assert graph["nodes"][0]["data"]["words"] == ["Precio"]


# ---------------------------------------------------------------------------
# Walking it
# ---------------------------------------------------------------------------
def test_each_reply_button_is_an_exit_and_a_link_is_not():
    both = [{"id": "si", "title": "Sí"}, {"id": "web", "title": "Web", "url": "https://x.uy"}]
    graph = flow(
        node("asks", "message", text="¿Venís?", buttons=both),
        node("tells", "message", text="Mirá", buttons=both[1:]),
        node("if", "condition", test="open"),
        node("ai", "action", do="hand_to_ai"),
        edges=[],
    )
    assert [g.ports(n) for n in graph["nodes"]] == [("si",), ("next",), ("yes", "no"), ()]


def test_a_link_still_to_write_is_not_a_reply_button():
    empty = {"id": "web", "title": "Web", "url": " "}
    graph = flow(node("tells", "message", text="Mirá", buttons=[empty]), edges=[])
    assert g.ports(graph["nodes"][0]) == ("next",)
    assert with_message(text="Mirá", buttons=[empty]) == ["bad_link"]


def test_writing_the_title_of_a_button_is_like_tapping_it():
    graph = flow(
        node(
            "m",
            "message",
            text="¿Qué buscás?",
            options=[{"id": "a", "title": "Horarios"}, {"id": "b", "title": "👍"}],
        ),
        edges=[],
    )
    message = graph["nodes"][0]
    assert g.typed(message, " ¡HORARIOS! ") == "a"
    assert g.typed(message, "👍") == "b"
    assert g.typed(message, "los horarios de mañana") is None
    assert g.typed(message, "") is None


def test_a_tap_names_the_message_it_was_in():
    assert g.read_payload(g.payload(12, "si")) == (12, "si")
    for other in (None, 5, "", "Precios", "poll:1:2", "flow:x:si", "flow:1:", "flow:1:a b"):
        assert g.read_payload(other) is None


# ---------------------------------------------------------------------------
# What to fix before publishing
# ---------------------------------------------------------------------------
def test_a_whole_flow_has_nothing_to_fix():
    graph = flow(
        HELLO,
        node(
            "hello",
            "message",
            text="¿En qué te ayudo?",
            buttons=[{"id": "p", "title": "Precios"}, {"id": "h", "title": "Horarios"}],
        ),
        node(
            "price",
            "message",
            text="Acá están",
            buttons=[{"id": "w", "title": "Ver", "url": "https://x.uy"}],
        ),
        node("later", "wait", minutes=120),
        node("seen", "message", text="¿Pudiste verlo?"),
        node("open", "condition", test="open"),
        node("tag", "action", do="add_label", value="consulta"),
        # Asking again from the start is fine: it waits for the customer.
        edges=[
            line("start", "hello"),
            line("hello", "price", "p"),
            line("price", "later"),
            line("later", "seen"),
            line("hello", "open", "h"),
            line("open", "tag", "yes"),
            line("tag", "hello"),
        ],
    )
    assert g.problems(graph, g.WHATSAPP) == []
    assert g.problems(graph, g.INSTAGRAM) == []


def test_a_flow_needs_a_beginning_that_leads_somewhere():
    assert g.problems(g.clean({}), g.WHATSAPP) == [{"node": None, "code": "no_start"}]
    alone = flow(node("start", "start"), edges=[])
    assert [p["code"] for p in g.problems(alone, g.WHATSAPP)] == ["leads_nowhere", "no_words"]


def test_what_each_network_takes_in_a_message():
    def items(count: int, title: str = "Opción") -> list[dict[str, str]]:
        return [{"id": f"i{i}", "title": f"{title} {i}"} for i in range(count)]

    web = {"id": "web", "title": "Web", "url": "https://x.uy"}
    image = "https://x.uy/a.jpg"
    assert with_message() == ["empty_message"]
    assert with_message(image=image) == []
    assert with_message(buttons=items(2)) == ["buttons_need_text"]
    assert with_message(text="x", buttons=items(4)) == ["too_many"]
    assert with_message(text="x", buttons=items(1), options=items(2)) == ["buttons_or_options"]
    assert with_message(
        text="x", buttons=[{"id": "a", "title": "Sí"}, {"id": "b", "title": "si"}]
    ) == ["repeated_title"]
    assert with_message(text="x", buttons=[{"id": "a", "title": ""}]) == ["no_title"]
    assert with_message(text="x", buttons=[{**web, "url": "javascript:alert(1)"}]) == ["bad_link"]
    # A title of 22: a row of a list on WhatsApp, nothing else.
    long = items(2, "Con un título de 22 ")
    assert with_message(text="x", options=long) == []
    assert with_message(text="x", buttons=long) == ["title_too_long"]
    assert with_message(g.INSTAGRAM, text="x", options=long) == ["title_too_long"]
    assert with_message(text="x", options=items(11)) == ["too_many"]
    assert with_message(g.INSTAGRAM, text="x", options=items(11)) == []
    # A button with a link goes alone on WhatsApp.
    assert with_message(text="x", buttons=[web, *items(1)]) == ["link_goes_alone"]
    assert with_message(g.INSTAGRAM, text="x", buttons=[web, *items(1)]) == []
    assert with_message(text="x", image=image, options=items(2)) == ["options_without_image"]
    assert with_message(g.INSTAGRAM, text="x", image=image, options=items(2)) == []


def test_how_long_the_text_can_be():
    yes = [{"id": "a", "title": "Sí"}]
    assert with_message(text="x" * 4096) == []
    assert with_message(text="x" * 4097) == ["text_too_long"]
    assert with_message(text="x" * 1025, buttons=yes) == ["text_too_long"]
    assert with_message(text="x" * 1025, image="https://x.uy/a.jpg") == ["text_too_long"]
    assert with_message(g.INSTAGRAM, text="x" * 1000) == []
    # Instagram counts bytes, except inside a template with buttons.
    assert with_message(g.INSTAGRAM, text="ñ" * 501) == ["text_too_long"]
    assert with_message(g.INSTAGRAM, text="ñ" * 640, buttons=yes) == []
    assert with_message(g.INSTAGRAM, text="ñ" * 641, buttons=yes) == ["text_too_long"]
    # The notice that it answers by itself needs its room.
    assert with_message(g.INSTAGRAM, text="ñ" * 640, buttons=yes, notice=True) == ["text_too_long"]


def test_a_comment_gets_one_text_first():
    def started(first: dict[str, Any], **data: Any) -> list[str]:
        start = node("start", "start", on="comment", **{"post": "any", **data})
        graph = flow(start, first, edges=[line("start", first["id"])])
        return [p["code"] for p in g.problems(graph, g.INSTAGRAM)]

    text = node("m", "message", text="Acá va")
    assert started(text) == []
    assert started(text, post="17900000000000001") == []
    assert started(text, post="") == ["no_post"]
    assert started(text, post="../me") == ["no_post"]
    assert started(node("m", "message", text="x", image="https://x.uy/a.jpg")) == [
        "comment_gets_a_text"
    ]
    assert started(node("c", "condition", test="open")) == ["comment_gets_a_text"]
    only_instagram = flow(
        node("start", "start", on="comment", post="any"), text, edges=[line("start", "m")]
    )
    assert [p["code"] for p in g.problems(only_instagram, g.WHATSAPP)] == ["not_on_this_network"]


def test_blocks_that_are_not_finished():
    def only(unfinished: dict[str, Any], network: str = g.INSTAGRAM) -> list[str]:
        graph = flow(HELLO, unfinished, edges=[line("start", unfinished["id"])])
        return [p["code"] for p in g.problems(graph, network)]

    assert only(node("w", "wait", minutes=0)) == ["bad_wait"]
    assert only(node("w", "wait", minutes=24 * 60)) == ["bad_wait"]
    assert only(node("w", "wait", minutes=23 * 60)) == []
    assert only(node("c", "condition", test="label")) == ["missing_value"]
    assert only(node("c", "condition", test="words")) == ["no_words"]
    assert only(node("c", "condition", test="follows")) == []
    assert only(node("c", "condition", test="follows"), g.WHATSAPP) == ["not_on_this_network"]
    assert only(node("a", "action", do="assign_team")) == ["missing_value"]
    assert only(node("a", "action", do="opportunity")) == []
    # Nobody gets there: it can stay unfinished.
    loose = flow(
        HELLO, node("m", "message", text="Hola"), node("w", "wait"), edges=[line("start", "m")]
    )
    assert g.problems(loose, g.WHATSAPP) == []


def test_going_round_without_waiting_for_the_customer():
    graph = flow(
        HELLO,
        node("a", "message", text="Uno"),
        node("w", "wait", minutes=60),
        node("b", "message", text="Dos"),
        edges=[line("start", "a"), line("a", "w"), line("w", "b"), line("b", "a")],
    )
    (problem,) = g.problems(graph, g.WHATSAPP)
    assert problem["code"] == "circle"
    assert problem["node"] in ("a", "w", "b")
