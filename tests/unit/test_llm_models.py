"""What each chat model needs in the request."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest

from app.core import llm
from app.core.config import get_settings
from app.domains.usage.ai import cost_of

TOOL = {"type": "function", "function": {"name": "x", "parameters": {"type": "object"}}}


@pytest.mark.parametrize(
    ("model", "tools", "effort"),
    [("gpt-6-luna", [TOOL], "none"), ("gpt-6-luna", None, None), ("gpt-5.4-mini", [TOOL], None)],
)
async def test_the_gpt_6_family_takes_tools_only_without_reasoning(monkeypatch, model, tools, effort):
    sent: list[dict] = []

    async def post(self, url, *, json, **_):
        sent.append(json)
        body = {"model": model, "choices": [{"message": {"content": "ok"}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(get_settings(), "openai_agent_model", model)
    await llm.chat_completion(messages=[{"role": "user", "content": "hola"}], tools=tools)
    assert sent[0].get("reasoning_effort") == effort, json.dumps(sent)


def test_luna_has_a_price():
    assert cost_of(
        "gpt-6-luna", input_tokens=1_000_000, cached_tokens=0, output_tokens=1_000_000
    ) == Decimal("0.60")
