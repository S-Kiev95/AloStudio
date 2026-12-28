"""What each chat model needs in the request."""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from app.core import llm
from app.core.config import get_settings
from app.domains.usage.ai import cost_of

TOOL = {"type": "function", "function": {"name": "x", "parameters": {"type": "object"}}}


USER = {"role": "user", "content": "hola"}


def _message(text: str, phase: str | None = None) -> dict:
    return {"type": "message", "phase": phase, "content": [{"type": "output_text", "text": text}]}


@pytest.fixture
def openai(monkeypatch):
    """What was asked, by URL; ``output`` is what the model answers with tools."""
    asked: list[tuple[str, dict]] = []
    output = [_message("ok")]

    async def post(self, url, *, json, **_):
        asked.append((url.rsplit("/v1/", 1)[1], json))
        body = {"output": output, "choices": [{"message": {"content": "ok"}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    return asked, output


@pytest.mark.parametrize(
    ("model", "reasoning"), [("gpt-6-luna", {"effort": "none"}), ("gpt-5.4-mini", None)]
)
async def test_tools_go_through_the_responses_api(monkeypatch, openai, model, reasoning):
    asked, _ = openai
    monkeypatch.setattr(get_settings(), "openai_agent_model", model)
    await llm.chat_completion(messages=[USER], tools=[TOOL], tool_choice="none")
    ((url, sent),) = asked
    assert url == "responses"
    assert sent.get("reasoning") == reasoning
    assert sent["store"] is False and sent["parallel_tool_calls"] is False
    assert sent["tool_choice"] == "none"
    assert sent["tools"] == [
        {"type": "function", "strict": False, "name": "x", "parameters": {"type": "object"}}
    ]


async def test_without_tools_it_is_a_chat_completion(openai):
    asked, _ = openai
    message = await llm.chat_completion(messages=[USER])
    assert asked[0][0] == "chat/completions" and message["content"] == "ok"


@pytest.mark.parametrize(
    ("written", "sent"),
    [
        (
            [("¿Tu nombre?", "commentary"), ("¿Me decís tu nombre?", "final_answer")],
            "¿Me decís tu nombre?",
        ),
        ([("¿Tu nombre?", "commentary"), ("", "final_answer")], "¿Tu nombre?"),
        ([("Hola.", None)], "Hola."),  # GPT-4o doesn't say which is which
        ([], ""),
    ],
)
async def test_the_customer_reads_the_answer_not_its_draft(openai, written, sent):
    _, output = openai
    output[:] = [_message(text, phase) for text, phase in written]
    message = await llm.chat_completion(messages=[USER], tools=[TOOL])
    assert message == {"content": sent, "tool_calls": []}


async def test_a_tool_call_comes_and_goes_back_as_the_agents_keep_it(openai):
    asked, output = openai
    output[:] = [
        _message("Lo busco.", "commentary"),
        {"type": "function_call", "id": "fc_1", "call_id": "c1", "name": "x", "arguments": "{}"},
    ]
    step = await llm.chat_completion(messages=[USER], tools=[TOOL])
    assert step["content"] == "Lo busco."
    assert step["tool_calls"] == [
        {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}}
    ]
    result = {"role": "tool", "tool_call_id": "c1", "content": "nada"}
    past = [USER, {"role": "assistant", "content": "¡Hola!"}, USER]
    await llm.chat_completion(messages=[*past, {"role": "assistant", **step}, result], tools=[TOOL])
    assert asked[1][1]["input"] == [
        USER,
        {"role": "assistant", "content": "¡Hola!", "phase": "final_answer"},
        USER,
        {"role": "assistant", "content": "Lo busco.", "phase": "commentary"},
        {"type": "function_call", "call_id": "c1", "name": "x", "arguments": "{}"},
        {"type": "function_call_output", "call_id": "c1", "output": "nada"},
    ]


async def test_a_refused_step_says_why(monkeypatch):
    async def post(self, url, **_):
        body = {"error": {"message": "no such model"}}
        return httpx.Response(404, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(llm.LlmError, match="no such model"):
        await llm.chat_completion(messages=[USER], tools=[TOOL])


def test_luna_has_a_price():
    assert cost_of(
        "gpt-6-luna", input_tokens=1_000_000, cached_tokens=0, output_tokens=1_000_000
    ) == Decimal("0.60")
