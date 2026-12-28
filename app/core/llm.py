"""Minimal async OpenAI client for Help-Center embedding search and the
agent chat.

Ports the pieces of Chatwoot's Captain LLM stack that the Help-Center
semantic search actually uses:

  * ``Captain::Llm::EmbeddingService#get_embedding`` → :func:`embed_text`
  * ``Enterprise::Concerns::Article#generate_article_search_terms`` →
    :func:`generate_search_terms` (a ``gpt-4o`` JSON-mode completion that
    expands an article into diverse search terms)

and adds :func:`chat_completion`, one step of the agent chat
(``app.domains.agent``) with function calling.

We talk to the REST API over ``httpx`` directly rather than pulling in the
``openai`` SDK — three endpoints, no streaming. Everything is gated on
``settings.openai_api_key``: with no key the feature is off and callers
fall back to ILIKE search.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Must match the ``vector(1536)`` column on ``article_embeddings``. We pass
# it as ``dimensions`` so a 3-large model still projects down to fit.
EMBEDDING_DIM = 1536

_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
# A chat step can think before calling a tool or answering.
_CHAT_TIMEOUT = httpx.Timeout(90.0, connect=10.0)
# Room for the model's reasoning plus a short answer.
_CHAT_MAX_COMPLETION_TOKENS = 4096

_SEARCH_TERMS_SYSTEM_PROMPT = (
    "For the provided article content, generate potential search query "
    "keywords and snippets that can be used to generate the embeddings.\n"
    "Ensure the search terms are as diverse as possible but capture the "
    "essence of the article and are super related to the articles.\n"
    "Don't return any terms if there aren't any terms of relevance.\n"
    "Always return results in valid JSON of the following format\n"
    '{\n  "search_terms": []\n}'
)


class LlmError(RuntimeError):
    """Raised when an OpenAI call fails. Callers treat it as best-effort."""


def embedding_search_enabled() -> bool:
    """True when an OpenAI key is configured (installation-level gate)."""
    return bool(get_settings().openai_api_key)


def _auth_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {get_settings().openai_api_key}",
        "Content-Type": "application/json",
    }


async def embed_text(text: str) -> list[float]:
    """Return the embedding vector for ``text`` (``[]`` for blank input).

    Mirrors ``EmbeddingService#get_embedding`` — blank content short-
    circuits to an empty vector so callers can skip the row entirely.
    """
    if not text or not text.strip():
        return []
    await _check_budget()
    settings = get_settings()
    payload = {
        "model": settings.openai_embedding_model,
        "input": text,
        "dimensions": EMBEDDING_DIM,
    }
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.openai_base_url.rstrip('/')}/v1/embeddings",
                headers=_auth_headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        _record(settings.openai_embedding_model, data)
        vector = data["data"][0]["embedding"]
        if not isinstance(vector, list):
            raise LlmError("embedding response had no vector")
        return [float(x) for x in vector]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LlmError(f"embedding failed: {exc}") from exc


async def generate_search_terms(
    *, title: str, description: str | None, content: str | None
) -> list[str]:
    """Expand an article into diverse search terms via the chat model.

    Mirrors ``generate_article_search_terms``: a JSON-mode ``gpt-4o``
    completion returning ``{"search_terms": [...]}``. Returns ``[]`` on a
    malformed/empty response rather than raising, so indexing a quirky
    article never hard-fails.
    """
    await _check_budget()
    settings = get_settings()
    user_content = (
        f"title: {title} \n description: {description or ''} \n "
        f"content: {content or ''}"
    )
    payload = {
        "model": settings.openai_chat_model,
        "messages": [
            {"role": "system", "content": _SEARCH_TERMS_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.openai_base_url.rstrip('/')}/v1/chat/completions",
                headers=_auth_headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        _record(settings.openai_chat_model, data)
        raw = data["choices"][0]["message"]["content"]
        parsed = json.loads(raw)
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LlmError(f"search-term generation failed: {exc}") from exc
    terms = parsed.get("search_terms") if isinstance(parsed, dict) else None
    if not isinstance(terms, list):
        return []
    return [str(t).strip() for t in terms if str(t).strip()]


async def chat_completion(
    *,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
    response_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One step of the agent chat: the assistant message the model returns,
    with ``content`` and, when it wants to run tools, ``tool_calls``.

    One tool call per step (``parallel_tool_calls: false``) so a write the
    user has to confirm never travels next to another call.
    ``response_format`` (OpenAI's structured outputs) forces the answer's
    shape; only without ``tools``.
    """
    await _check_budget()
    if tools:
        return await _step_with_tools(messages, tools, tool_choice)
    settings = get_settings()
    payload: dict[str, Any] = {
        "model": settings.openai_agent_model,
        "messages": messages,
        "max_completion_tokens": _CHAT_MAX_COMPLETION_TOKENS,
    }
    if response_format:
        payload["response_format"] = response_format
    try:
        async with httpx.AsyncClient(timeout=_CHAT_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.openai_base_url.rstrip('/')}/v1/chat/completions",
                headers=_auth_headers(),
                json=payload,
            )
            if resp.status_code >= 400:
                raise LlmError(
                    f"chat completion failed: HTTP {resp.status_code} {_error_message(resp)}"
                )
            data = resp.json()
            _record(settings.openai_agent_model, data)
            message = data["choices"][0]["message"]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LlmError(f"chat completion failed: {exc}") from exc
    if not isinstance(message, dict):
        raise LlmError("chat completion returned no message")
    return message


async def _step_with_tools(
    messages: list[dict[str, Any]], tools: list[dict[str, Any]], tool_choice: str | None
) -> dict[str, Any]:
    """Through the Responses API. With tools, GPT-5.4 and GPT-6 write a draft
    (``commentary``) before the answer; Chat Completions joins both and the
    customer read the same message twice (Luna, 9 of 10 complaints on
    2026-12-24). Takes and returns Chat Completions' shapes: they are what the
    agents keep."""
    settings = get_settings()
    payload: dict[str, Any] = {
        "model": settings.openai_agent_model,
        "input": _input_items(messages),
        "tools": [{"type": "function", "strict": False, **t["function"]} for t in tools],
        "parallel_tool_calls": False,
        "max_output_tokens": _CHAT_MAX_COMPLETION_TOKENS,
        # This API keeps what it is sent unless told not to.
        "store": False,
    }
    if settings.openai_agent_model.startswith("gpt-6"):
        # A chat answers right away, and thinking is paid as output.
        payload["reasoning"] = {"effort": "none"}
    if tool_choice:
        payload["tool_choice"] = tool_choice
    try:
        async with httpx.AsyncClient(timeout=_CHAT_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.openai_base_url.rstrip('/')}/v1/responses",
                headers=_auth_headers(),
                json=payload,
            )
            if resp.status_code >= 400:
                raise LlmError(f"chat step failed: HTTP {resp.status_code} {_error_message(resp)}")
            data = resp.json()
            _record(settings.openai_agent_model, data)
            return _as_message(data["output"])
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise LlmError(f"chat step failed: {exc}") from exc


def _as_message(output: list[dict[str, Any]]) -> dict[str, Any]:
    """What the model answered and the tools it wants to run. The draft counts
    only when there is no answer."""
    draft = answer = ""
    calls: list[dict[str, Any]] = []
    for item in output:
        if item["type"] == "function_call":
            function = {"name": item["name"], "arguments": item["arguments"]}
            calls.append({"id": item["call_id"], "type": "function", "function": function})
        elif item["type"] == "message":
            text = "".join(part.get("text") or "" for part in item["content"]).strip()
            if item.get("phase") == "commentary":
                draft = text or draft
            else:
                answer = text or answer
    return {"content": answer or draft, "tool_calls": calls}


def _input_items(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Chat Completions' messages as the Responses API's input."""
    items: list[dict[str, Any]] = []
    for m in messages:
        content = m.get("content") or ""
        if m["role"] == "tool":
            result = {"type": "function_call_output", "call_id": m["tool_call_id"]}
            items.append({**result, "output": content})
            continue
        calls = m.get("tool_calls") or []
        if content:
            item = {"role": m["role"], "content": content}
            if m["role"] == "assistant":
                item["phase"] = "commentary" if calls else "final_answer"
            items.append(item)
        items += [{"type": "function_call", "call_id": c["id"], **c["function"]} for c in calls]
    return items


async def _check_budget() -> None:
    """Spend cap (F6): the account's AI cap reached → no call."""
    from app.domains.usage.ai import ai_budget_reached

    if await ai_budget_reached():
        raise LlmError("ai spend cap reached for this month")


def _record(model: str, data: Any) -> None:
    """Spend tracking (F6): the response's ``usage`` goes to the account
    scope the caller opened, if any. The model OpenAI reports wins over the
    configured alias, unless only the alias has a price."""
    from app.domains.usage.ai import price_of, record_ai_call

    if isinstance(data, dict):
        reported = str(data.get("model") or model)
        record_ai_call(reported if price_of(reported) else model, data.get("usage"))


def _error_message(resp: httpx.Response) -> str:
    """OpenAI's own explanation of a failed request (never echoes the key)."""
    try:
        return str(resp.json()["error"]["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return resp.text[:300]


__all__ = [
    "EMBEDDING_DIM",
    "LlmError",
    "chat_completion",
    "embed_text",
    "embedding_search_enabled",
    "generate_search_terms",
]
