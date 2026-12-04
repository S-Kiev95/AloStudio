"""The voice process turns the backend's tool specs into Gemini's."""

from __future__ import annotations

import pytest

pytest.importorskip("pipecat")

from app.voice.bot import business_tools


def test_only_the_known_tools_reach_gemini():
    schemas = business_tools(
        [
            {
                "name": "book_appointment",
                "description": "Agenda una cita.",
                "parameters": {
                    "type": "object",
                    "properties": {"starts_at": {"type": "string"}},
                    "required": ["starts_at"],
                },
            },
            {"name": "delete_everything", "description": "x", "parameters": {}},
        ]
    )
    assert [s.name for s in schemas] == ["book_appointment"]
    assert schemas[0].properties == {"starts_at": {"type": "string"}}
    assert schemas[0].required == ["starts_at"]


def test_handoff_can_skip_the_live_pass_when_the_customer_leaves():
    from app.voice.bot import HANDOFF

    assert HANDOFF.properties["el_cliente_se_va"]["type"] == "boolean"
    # Optional: the AI only sends it when the customer is saying goodbye.
    assert "el_cliente_se_va" not in HANDOFF.required
