"""F20 — the statistics of a poll or form, on plain sends and answers: the
funnel per contact, which send an answer belongs to, the period and the
viewer's zone, and what each kind of question's answers say."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.domains.campaigns import survey_stats as ss
from app.domains.conversations.models import (
    MESSAGE_STATUS_DELIVERED,
    MESSAGE_STATUS_FAILED,
    MESSAGE_STATUS_READ,
    MESSAGE_STATUS_SENT,
)

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _send(
    contact: int, minutes: int = 0, status: int = MESSAGE_STATUS_DELIVERED, source: str = "chat"
):
    return ss.Send(
        contact_id=contact, at=T0 + timedelta(minutes=minutes), status=status, source=source
    )


def _answer(contact: int, minutes: int, **values):
    return ss.Answer(contact_id=contact, at=T0 + timedelta(minutes=minutes), values=values)


def test_the_funnel_counts_contacts_and_an_answer_means_it_arrived():
    sends = [
        _send(1, status=MESSAGE_STATUS_READ),
        _send(1, 5, status=MESSAGE_STATUS_READ),  # the same contact, again
        _send(2, status=MESSAGE_STATUS_DELIVERED),
        _send(3, status=MESSAGE_STATUS_SENT),  # WhatsApp never said it arrived
        _send(4, status=MESSAGE_STATUS_FAILED),
    ]
    answers = [_answer(1, 30, answer="A"), _answer(3, 90, answer="B")]
    stats, in_period = ss.overview(sends=sends, answers=answers, filters=ss.Filters(), labels={})
    funnel = stats["funnel"]
    assert (funnel["messages"], funnel["failed"], funnel["reached"]) == (5, 1, 3)
    # Contact 3 answered: it got the message and read it.
    assert (funnel["delivered"], funnel["read"], funnel["answered"]) == (3, 2, 2)
    assert (funnel["pending"], funnel["response_rate"], funnel["read_rate"]) == (1, 66.7, 66.7)
    # Contact 1 answered 25 minutes after its second send, contact 3 after 90.
    timing = stats["timing"]
    assert timing["measured"] == 2 and timing["median_minutes"] == 57.5
    assert (timing["within_hour"], timing["within_day"], timing["later"]) == (1, 2, 0)
    assert [a.contact_id for a in in_period] == [3, 1]


def test_an_answer_belongs_to_the_last_send_before_it():
    sends = [
        _send(1, 0),
        _send(1, 60, source="campaign:7"),
        _send(2, 0, source="campaign:7", status=MESSAGE_STATUS_FAILED),
        _send(2, 10),
    ]
    answers = [_answer(1, 90), _answer(2, 20), _answer(3, 5)]
    stats, _ = ss.overview(
        sends=sends, answers=answers, filters=ss.Filters(), labels={"campaign:7": "Promo"}
    )
    by_key = {s["key"]: s for s in stats["sources"]}
    assert list(by_key) == ["chat", "campaign:7", "other"]
    assert by_key["campaign:7"]["label"] == "Promo"
    # Contact 2's campaign send failed: its answer came from the chat.
    assert [by_key[k]["answers"] for k in by_key] == [1, 1, 1]
    assert by_key["campaign:7"]["reached"] == 1
    # Contact 1 answered after the campaign: the chat before it doesn't get it.
    assert [(by_key[k]["reached"], by_key[k]["answered"]) for k in ("chat", "campaign:7")] == [
        (2, 1),
        (1, 1),
    ]
    assert (stats["funnel"]["reached"], stats["funnel"]["answered"]) == (2, 2)
    only, in_period = ss.overview(
        sends=sends, answers=answers, filters=ss.Filters(source="campaign:7"), labels={}
    )
    assert (only["funnel"]["messages"], only["funnel"]["reached"]) == (2, 1)
    assert [a.contact_id for a in in_period] == [1]


def test_a_reminder_gets_the_answers_that_came_after_it():
    sends = [_send(1, 0, source="campaign:7"), _send(1, 60), _send(2, 0, source="campaign:7")]
    answers = [_answer(1, 90)]
    stats, _ = ss.overview(sends=sends, answers=answers, filters=ss.Filters(), labels={})
    by_key = {s["key"]: s for s in stats["sources"]}
    assert (by_key["campaign:7"]["reached"], by_key["campaign:7"]["answered"]) == (2, 0)
    assert (by_key["chat"]["reached"], by_key["chat"]["answered"]) == (1, 1)
    assert (stats["funnel"]["reached"], stats["funnel"]["answered"]) == (2, 1)
    campaign, _ = ss.overview(
        sends=sends, answers=answers, filters=ss.Filters(source="campaign:7"), labels={}
    )
    assert (campaign["funnel"]["answered"], campaign["funnel"]["response_rate"]) == (0, 0.0)


def test_the_period_and_the_viewers_zone():
    sends = [_send(1, 0), _send(2, 60 * 24 * 3)]
    # 23:00 UTC is 20:00 in Uruguay (UTC-3), the same day.
    answers = [_answer(1, 60 * 11)]
    filters = ss.Filters(
        since=T0 - timedelta(hours=1), until=T0 + timedelta(days=1), offset_minutes=-180
    )
    stats, _ = ss.overview(sends=sends, answers=answers, filters=filters, labels={})
    assert stats["funnel"]["messages"] == 1
    assert stats["by_day"] == [
        {"date": "2026-12-01", "sends": 1, "answers": 1},
        {"date": "2026-12-02", "sends": 0, "answers": 0},
    ]
    assert stats["by_weekday_hour"][T0.weekday()][20] == 1


def test_the_panels_query():
    filters = ss.filters_from_query("1764590400", "", "campaign:3", "-3")
    assert filters.since == datetime.fromtimestamp(1764590400, tz=UTC)
    assert filters.until is None
    assert (filters.source, filters.offset_minutes) == ("campaign:3", -180)
    loose = ss.filters_from_query(None, "x", "all", "nope")
    assert (loose.since, loose.until, loose.source, loose.offset_minutes) == (None, None, None, 0)
    # Out of range: no error, and no zone past ±14 h.
    wild = ss.filters_from_query("0", "99999999999999999999", None, "inf")
    assert (wild.since, wild.until, wild.offset_minutes) == (ss.EARLIEST, None, 0)
    assert ss.filters_from_query(None, None, None, "20").offset_minutes == 14 * 60


def test_the_agents_arguments():
    filters = ss.filters_for_agent("2026-12-01", "2026-12-31T23:59:59-03:00", "chat", -3)
    # A date without an offset is the asker's midnight, not UTC's.
    assert filters.since == datetime(2026, 12, 1, 3, tzinfo=UTC)
    assert filters.until == datetime(2027, 1, 1, 2, 59, 59, tzinfo=UTC)
    assert (filters.source, filters.offset_minutes) == ("chat", -180)
    try:
        ss.filters_for_agent("ayer", None, None, None)
    except ValueError as exc:
        assert "since" in str(exc)
    else:
        raise AssertionError("a date that isn't ISO 8601 is refused")
    wide = ss.filters_for_agent("0001-01-01", "9999-12-31", None, float("inf"))
    assert (wide.since, wide.until, wide.offset_minutes) == (ss.EARLIEST, ss.LATEST, 0)
    # The series stops today, however far the period goes.
    stats, _ = ss.overview(sends=[_send(1)], answers=[], filters=wide, labels={})
    assert stats["by_day"][-1]["date"] <= datetime.now(UTC).date().isoformat()


def test_options_with_their_share_of_those_who_answered():
    one = ss.options_summary(["A", "B", "C"], ["A", "A", "B", None, "Z"], multi=False)
    assert one["answered"] == 3
    assert [(o["option"], o["count"], o["percent"]) for o in one["options"]] == [
        ("A", 2, 66.7),
        ("B", 1, 33.3),
        ("C", 0, 0.0),
    ]
    many = ss.options_summary(["A", "B"], [["A", "B"], ["A"], []], multi=True)
    assert many["answered"] == 2 and many["avg_picked"] == 1.5
    assert [o["percent"] for o in many["options"]] == [100.0, 50.0]


def test_numbers_by_value_or_in_six_ranges():
    few = ss.numbers_summary(["18", "20", "20", "abc", "", None, "19,5"])
    assert (few["answered"], few["min"], few["max"], few["median"]) == (4, 18, 20, 19.75)
    assert [(b["low"], b["high"], b["count"]) for b in few["buckets"]] == [
        (18, 18, 1),
        (19.5, 19.5, 1),
        (20, 20, 2),
    ]
    many = ss.numbers_summary([str(n) for n in range(1, 25)])
    assert [(b["low"], b["high"]) for b in many["buckets"]] == [
        (1, 4),
        (5, 8),
        (9, 12),
        (13, 16),
        (17, 20),
        (21, 24),
    ]
    assert sum(b["count"] for b in many["buckets"]) == 24
    # The table says "De 18 a 24", which a spreadsheet doesn't take for a date.
    assert ss.range_label(many["buckets"][0], "es") == "De 1 a 4"
    assert ss.range_label(few["buckets"][1], "es") == "19.5"
    decimals = ss.numbers_summary(
        ["0", "0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "100"]
    )
    ranges = [(b["low"], b["high"]) for b in decimals["buckets"]]
    assert ranges[0] == (0, 16.67) and ranges[-1] == (83.33, 100)
    assert len(set(ranges)) == 6 and sum(b["count"] for b in decimals["buckets"]) == 10
    assert ss.numbers_summary(["x"])["buckets"] == []


def test_how_numbers_are_read():
    # A thousands separator alone is left out; with both, the last one is the
    # decimal one; a lone comma is a decimal one; too big or not a number, out.
    summary = ss.numbers_summary(
        ["1.500", "1,500", "1.234,5", "0.500", "1,5", "1e400", "1e13", "nan", True]
    )
    assert summary["answered"] == 5
    assert (summary["min"], summary["max"]) == (0.5, 1500)
    assert [(b["low"], b["count"]) for b in summary["buckets"]] == [
        (0.5, 1),
        (1.5, 1),
        (1234.5, 1),
        (1500, 2),
    ]


def test_dates_first_last_and_per_month():
    # The last one is how older Flows send a date: milliseconds since 1970.
    summary = ss.dates_summary(["2027-03-01", "2027-03-15", "2027-04-02", "nope", "1767225600000"])
    assert (summary["answered"], summary["earliest"], summary["latest"]) == (
        4,
        "2026-01-01",
        "2027-04-02",
    )
    assert [(m["month"], m["count"]) for m in summary["by_month"]] == [
        ("2026-01", 1),
        ("2027-03", 2),
        ("2027-04", 1),
    ]


def test_texts_repeated_and_latest_emails_by_domain_phones_only_counted():
    text = ss.texts_summary(["Excel", "excel ", "Inglés", "ingles", "Python", ""], kind="text")
    assert (text["answered"], text["distinct"]) == (5, 3)
    assert [(x["value"], x["count"]) for x in text["top"]] == [("Excel", 2), ("Inglés", 2)]
    assert text["recent"][0] == "Excel"
    email = ss.texts_summary(["a@gmail.com", "b@Gmail.com", "c@ctc.edu.uy"], kind="email")
    assert email["domains"][0] == {"value": "gmail.com", "count": 2, "percent": 66.7}
    assert "recent" not in email
    assert ss.texts_summary(["099", "099"], kind="phone") == {"answered": 2, "distinct": 1}


def test_a_question_left_empty_counts_as_skipped():
    summary = ss.question_summary({"key": "k", "label": "L", "type": "text"}, ["a", None, ""])
    assert (summary["answered"], summary["skipped"], summary["answered_rate"]) == (1, 2, 33.3)


def test_the_agent_reads_the_numbers_first_and_a_long_series_by_week_or_month():
    from app.mcp.tools.campaigns import _activity, _for_agent

    def days(n: int) -> list[dict[str, object]]:
        start = date(2026, 1, 1)
        return [
            {"date": (start + timedelta(days=i)).isoformat(), "sends": 1, "answers": i % 2}
            for i in range(n)
        ]

    assert _activity(days(10))["per"] == "day"
    weeks = _activity(days(200))
    # 2026-01-01 is a Thursday: its week starts on Monday 2025-12-29.
    assert weeks["per"] == "week" and weeks["items"][0]["from"] == "2025-12-29"
    assert sum(i["sends"] for i in weeks["items"]) == 200
    assert _activity(days(500))["per"] == "month"

    question = {"key": "idea", "type": "text", "top": [{"value": "x" * 500, "count": 2}]}
    question["recent"] = [f"respuesta {i}" for i in range(15)]
    stats = {
        "poll": {"id": 4, "question": "¿Qué curso?", "options": ["A", "B"]},
        "filters": {},
        "funnel": {},
        "answers": {},
        "timing": {},
        "by_day": days(3),
        "by_weekday_hour": [[0] * 24 for _ in range(7)],
        "sources": [],
        "questions": [question],
        "breakdown": [{"section": "x"}],
    }
    out = _for_agent(stats, "poll")
    assert list(out)[:3] == ["poll", "filters", "funnel"] and list(out)[-1] == "activity"
    assert "options" not in out["poll"] and "breakdown" not in out
    (read,) = out["questions"]
    assert len(read["recent"]) == 5 and len(read["top"][0]["value"]) == 161
