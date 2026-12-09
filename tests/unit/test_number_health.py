"""F5 — reading a WhatsApp number's health from Meta: tiers, what counts as
a change worth telling, and how long a paced send takes."""

from __future__ import annotations

from app.domains.whatsapp.business import parse_health_status
from app.domains.whatsapp.number_health import Capacity, changes, reading, tier_limit


def test_tiers_are_contacts_per_day():
    assert tier_limit("TIER_250") == 250
    assert tier_limit("tier_2k") == 2000
    assert tier_limit("TIER_100K") == 100000
    # No cap to pace by: unlimited, or a value Meta may add later.
    assert tier_limit("TIER_UNLIMITED") is None
    assert tier_limit("TIER_NEW") is None
    assert tier_limit(None) is None


def test_the_worst_entity_decides_whether_the_number_can_send():
    health = parse_health_status(
        {
            # Meta's own summary has read AVAILABLE with an entity limited.
            "can_send_message": "AVAILABLE",
            "entities": [
                {"entity_type": "PHONE_NUMBER", "id": "1", "can_send_message": "AVAILABLE"},
                {
                    "entity_type": "WABA",
                    "id": "2",
                    "can_send_message": "LIMITED",
                    "additional_info": ["Your account is limited.", "Your account is limited."],
                },
                {
                    "entity_type": "BUSINESS",
                    "id": "BIZ-9",
                    "can_send_message": "BLOCKED",
                    "errors": [
                        {
                            "error_code": 141006,
                            "error_description": "Payment method missing.",
                            "possible_solution": "Add a payment method.",
                        }
                    ],
                },
            ],
        }
    )
    assert health == {
        "can_send": "BLOCKED",
        "problems": [
            {"description": "Your account is limited.", "solution": None},
            {"description": "Payment method missing.", "solution": "Add a payment method."},
        ],
        "business_id": "BIZ-9",
    }
    assert parse_health_status(None) is None
    assert parse_health_status({"entities": []}) == {
        "can_send": None,
        "problems": [],
        "business_id": None,
    }


def test_calling_errors_are_left_out_of_the_problems():
    # As Meta answers for a number with the calling API off (seen on staging).
    health = parse_health_status(
        {
            "can_send_message": "BLOCKED",
            "entities": [
                {
                    "entity_type": "PHONE_NUMBER",
                    "id": "1",
                    "can_send_message": "AVAILABLE",
                    "can_receive_call_sip": "BLOCKED",
                    "errors": [
                        {
                            "error_code": 138024,
                            "error_description": "Calling cannot use SIP because it is not enabled",
                        }
                    ],
                },
                {
                    "entity_type": "WABA",
                    "id": "2",
                    "can_send_message": "BLOCKED",
                    "errors": [
                        {
                            "error_code": 141006,
                            "error_description": "There is an error with the payment method.",
                        }
                    ],
                },
                {
                    "entity_type": "APP",
                    "id": "3",
                    "can_send_message": "AVAILABLE",
                    "errors": [
                        {
                            "error_code": 138025,
                            "error_description": "This app has not configured a SIP server",
                        }
                    ],
                },
            ],
        }
    )
    assert health is not None
    assert health["can_send"] == "BLOCKED"
    assert health["problems"] == [
        {"description": "There is an error with the payment method.", "solution": None}
    ]


def _status(quality="GREEN", limit="TIER_2K", can_send="AVAILABLE"):
    return {
        "quality_rating": quality,
        "messaging_limit": limit,
        "health": {"can_send": can_send, "problems": [], "business_id": "BIZ-1"},
    }


def test_the_first_reading_tells_nothing():
    assert changes(None, reading(_status())) == []


def test_what_got_worse_or_recovered():
    before = reading(_status())
    worse = reading(_status(quality="RED", limit="TIER_250", can_send="BLOCKED"), before)
    assert [(c["kind"], c["before"], c["after"]) for c in changes(before, worse)] == [
        ("send_blocked", "AVAILABLE", "BLOCKED"),
        ("quality_down", "GREEN", "RED"),
        ("limit_down", "TIER_2K", "TIER_250"),
    ]
    better = reading(_status(quality="YELLOW", limit="TIER_UNLIMITED"), worse)
    assert [c["kind"] for c in changes(worse, better)] == ["send_ok", "quality_up", "limit_up"]
    assert changes(better, reading(_status(quality="YELLOW", limit="TIER_UNLIMITED"), better)) == []


def test_a_value_meta_did_not_give_keeps_the_last_one():
    before = reading(_status(can_send="BLOCKED"))
    before["problems"] = [{"description": "Blocked.", "solution": None}]
    after = reading({"quality_rating": None, "messaging_limit": None, "health": None}, before)
    assert (after["quality"], after["limit"], after["can_send"]) == ("GREEN", "TIER_2K", "BLOCKED")
    assert after["problems"] == before["problems"]
    assert after["business_id"] == "BIZ-1"
    # Neither a recovery nor a new problem.
    assert changes(before, after) == []
    # An unknown quality is not a change either.
    assert changes(reading(_status(quality="UNKNOWN")), reading(_status(quality="RED"))) == []


def test_a_paced_send_takes_what_is_left_today_then_the_whole_limit_each_day():
    capacity = Capacity(limit=250, used=200, frees_at=None)
    assert capacity.available == 50
    assert capacity.days_for(50) == 1
    assert capacity.days_for(51) == 2
    assert capacity.days_for(300) == 2
    assert capacity.days_for(301) == 3
    assert Capacity(limit=250, used=300, frees_at=None).available == 0
