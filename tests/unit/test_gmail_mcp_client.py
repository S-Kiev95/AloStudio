"""What Google's MCP server for Gmail answers, and what we make of it (F24)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
import respx

from app.domains.agent.external import NeedsApproval
from app.domains.gmail_mcp.client import URL, GmailMcpError, call_tool

ARGS = {"threadId": "t1"}
# A line separator inside a mail: it is not the end of a line of the stream.
MAIL = {"snippet": "Hola\u2028precio: 480"}


def _rpc(result: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": "1", "result": result, **extra}


def _error(text: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"isError": True, "content": [{"type": "text", "text": text}]}
    if meta is not None:
        result["_meta"] = {"google.com/error": meta}
    return result


def _question(**field: Any) -> dict[str, Any]:
    choice = {
        "title": "¿Permitir que AloStudio use send_message?",
        "enum": ["ALLOW_ONCE", "DENY_ONCE"],
        "enumNames": ["Permitir una vez", "No permitir"],
        **field,
    }
    return {
        "resultType": "input_required",
        "requestState": "opaque",
        "inputRequests": {
            "approval_choice": {
                "method": "elicitation/create",
                "params": {
                    "mode": "form",
                    "message": "**Para:** marta@example.com",
                    "requestedSchema": {
                        "type": "object",
                        "properties": {"approval_choice": choice},
                    },
                },
            }
        },
    }


async def _call(respx_mock: respx.MockRouter, says: httpx.Response | Exception, **kw: Any) -> Any:
    respx_mock.post(URL).mock(side_effect=[says])
    return await call_tool("token", "get_thread", ARGS, **kw)


async def _code(respx_mock: respx.MockRouter, answer: httpx.Response | Exception) -> str:
    with pytest.raises(GmailMcpError) as exc:
        await _call(respx_mock, answer)
    return exc.value.code


async def test_a_call_says_all_google_needs(respx_mock: respx.MockRouter) -> None:
    got = await _call(respx_mock, httpx.Response(200, json=_rpc({"structuredContent": MAIL})))
    assert got == MAIL
    request = respx_mock.calls.last.request
    assert request.headers["Authorization"] == "Bearer token"
    assert request.headers["Mcp-Name"] == "get_thread"
    assert request.headers["Accept-Language"].startswith("es-419")
    params = json.loads(request.content)["params"]
    assert (params["name"], params["arguments"]) == ("get_thread", ARGS)
    # Without it Google can't ask the person, and refuses what it would ask about.
    assert params["_meta"]["io.modelcontextprotocol/clientCapabilities"] == {
        "elicitation": {"form": {}}
    }
    assert "inputResponses" not in params


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
async def test_the_answer_can_come_as_events(respx_mock: respx.MockRouter, newline: str) -> None:
    notice = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {}}
    answer = json.dumps(_rpc({"structuredContent": MAIL}), ensure_ascii=False)
    stream = f"event: message\ndata: {json.dumps(notice)}\n\nevent: message\ndata: {answer}\n\n"
    got = await _call(
        respx_mock,
        httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=stream.replace("\n", newline).encode(),
        ),
    )
    assert got == MAIL


async def test_an_answer_only_in_text_reads_too(respx_mock: respx.MockRouter) -> None:
    content = [{"type": "text", "text": json.dumps(MAIL)}]
    assert await _call(respx_mock, httpx.Response(200, json=_rpc({"content": content}))) == MAIL


async def test_googles_question_and_its_answer(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(NeedsApproval) as asked:
        await _call(respx_mock, httpx.Response(200, json=_rpc(_question())))
    assert asked.value.approval == {
        "state": "opaque",
        "message": "**Para:** marta@example.com",
        "question": "¿Permitir que AloStudio use send_message?",
        "options": [
            {"value": "ALLOW_ONCE", "label": "Permitir una vez"},
            {"value": "DENY_ONCE", "label": "No permitir"},
        ],
    }

    await _call(
        respx_mock,
        httpx.Response(200, json=_rpc({"structuredContent": {}})),
        answer={"state": "opaque", "choice": "ALLOW_ONCE"},
    )
    params = json.loads(respx_mock.calls.last.request.content)["params"]
    # The same call again, with what they chose.
    assert (params["name"], params["arguments"]) == ("get_thread", ARGS)
    assert params["requestState"] == "opaque"
    assert params["inputResponses"] == {
        "approval_choice": {"action": "accept", "content": {"approval_choice": "ALLOW_ONCE"}}
    }


@pytest.mark.parametrize(
    "result",
    [
        # Names that don't match the options: a wrong button would allow it.
        _question(enumNames=["Permitir una vez"]),
        _question(enum=None),
        {"resultType": "input_required", "requestState": "x", "inputRequests": {"other": {}}},
    ],
)
async def test_a_question_we_dont_know_is_never_shown(
    respx_mock: respx.MockRouter, result: dict[str, Any]
) -> None:
    assert await _code(respx_mock, httpx.Response(200, json=_rpc(result))) == "down"


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (httpx.Response(401), "revoked"),
        (httpx.Response(403, text="Gmail MCP API has not been used in project 1"), "forbidden"),
        (httpx.Response(403, text="Rate Limit Exceeded"), "quota"),
        (httpx.Response(429), "quota"),
        (httpx.Response(500, text="oops"), "down"),
        (httpx.Response(200, text="<html>"), "down"),
        (httpx.ConnectTimeout("slow"), "down"),
        (httpx.Response(400, json={"error": {"code": -32602, "message": "bad"}}), "tool"),
        (httpx.Response(200, json=_rpc(_error("Thread not found"))), "tool"),
        (
            httpx.Response(200, json=_rpc(_error("x", {"status": "RESOURCE_EXHAUSTED"}))),
            "quota",
        ),
        (
            httpx.Response(
                200, json=_rpc(_error("x", {"details": [{"reason": "UserDeniedAction"}]}))
            ),
            "denied",
        ),
        (
            httpx.Response(
                200, json=_rpc(_error("x", {"details": [{"reason": "AdminPolicyBlock"}]}))
            ),
            "blocked",
        ),
    ],
)
async def test_every_failure_has_its_code(
    respx_mock: respx.MockRouter, answer: httpx.Response | Exception, code: str
) -> None:
    assert await _code(respx_mock, answer) == code
