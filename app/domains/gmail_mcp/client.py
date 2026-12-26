"""Google's MCP server for Gmail, over httpx.

Its protocol (MCP 2026-07-28) keeps no session: every call is one POST that
says all it needs. Google may want to ask the person before it runs one: it
answers with the question (``NeedsApproval``), and the same call goes again
with what they chose.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import uuid4

import httpx

from app.domains.agent.external import NeedsApproval

log = logging.getLogger(__name__)

URL = "https://gmailmcp.googleapis.com/mcp/v1"
PROTOCOL = "2026-07-28"

_META = "io.modelcontextprotocol"
# What Google calls its question, asking and answering.
_CHOICE = "approval_choice"
_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class GmailMcpError(RuntimeError):
    """``code``: ``revoked`` (Google no longer accepts the connection),
    ``forbidden`` (the permission is missing), ``quota``, ``denied`` (the
    person told Google no), ``blocked`` (their Google administrator did),
    ``tool`` (Google refused the call, ``detail`` says why) or ``down``."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


async def call_tool(
    token: str,
    name: str,
    arguments: dict[str, Any],
    *,
    locale: str = "es",
    answer: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run one of Google's tools. ``answer``: the ``state`` of the question
    Google asked about this same call, and the person's ``choice``."""
    params: dict[str, Any] = {
        "name": name,
        "arguments": arguments,
        "_meta": {
            f"{_META}/protocolVersion": PROTOCOL,
            f"{_META}/clientInfo": {"name": "AloStudio", "version": "1.0"},
            f"{_META}/clientCapabilities": {"elicitation": {"form": {}}},
        },
    }
    if answer is not None:
        params["requestState"] = answer["state"]
        params["inputResponses"] = {
            _CHOICE: {"action": "accept", "content": {_CHOICE: answer["choice"]}}
        }
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        # Google writes its questions and errors in this language.
        "Accept-Language": f"{'es-419, es' if locale == 'es' else locale};q=0.9, en;q=0.8",
        "MCP-Protocol-Version": PROTOCOL,
        "Mcp-Method": "tools/call",
        "Mcp-Name": name,
    }
    body = {"jsonrpc": "2.0", "id": uuid4().hex, "method": "tools/call", "params": params}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as http:
            resp = await http.post(URL, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise GmailMcpError("down", type(exc).__name__) from exc
    return _payload(_result(resp))


def _result(resp: httpx.Response) -> dict[str, Any]:
    """The JSON-RPC result of an answer that worked."""
    if resp.status_code == 401:
        raise GmailMcpError("revoked")
    if resp.status_code == 429 or (resp.status_code == 403 and "rate limit" in resp.text.lower()):
        raise GmailMcpError("quota")
    if resp.status_code == 403:
        # Says if the API is off in the Google Cloud project.
        log.warning("gmail_mcp.forbidden %s", resp.text[:300])
        raise GmailMcpError("forbidden")
    body = _body(resp)
    if isinstance(body.get("error"), dict):
        raise GmailMcpError("tool", str(body["error"].get("message") or "")[:300])
    result = body.get("result")
    if resp.status_code >= 400 or not isinstance(result, dict):
        raise GmailMcpError("down", f"HTTP {resp.status_code}")
    return result


def _body(resp: httpx.Response) -> dict[str, Any]:
    """The answer, whether it came as JSON or as a stream of events (it is
    the last one: only notices go before it)."""
    text = resp.text
    if "text/event-stream" in resp.headers.get("content-type", ""):
        # Not ``splitlines``: it also cuts at separators a mail may contain.
        events = [
            "\n".join(line[5:].strip() for line in event.split("\n") if line.startswith("data:"))
            for event in text.replace("\r\n", "\n").split("\n\n")
        ]
        text = next((event for event in reversed(events) if event), "")
    try:
        body = json.loads(text)
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _payload(result: dict[str, Any]) -> dict[str, Any]:
    if result.get("resultType") == "input_required":
        raise NeedsApproval(_question(result))
    text = "\n".join(
        str(part.get("text") or "")
        for part in result.get("content") or []
        if isinstance(part, dict) and part.get("type") == "text"
    )
    if result.get("isError"):
        raise _tool_error(result, text)
    payload = result.get("structuredContent")
    if not isinstance(payload, dict):
        try:
            payload = json.loads(text)
        except ValueError:
            payload = None
    return payload if isinstance(payload, dict) else {"result": text}


def _question(result: dict[str, Any]) -> dict[str, Any]:
    try:
        asked = result["inputRequests"][_CHOICE]["params"]
        field = asked["requestedSchema"]["properties"][_CHOICE]
        values = [str(value) for value in field["enum"]]
        labels = [str(label) for label in field.get("enumNames") or values]
        return {
            "state": result["requestState"],
            "message": str(asked.get("message") or ""),
            "question": str(field.get("title") or ""),
            "options": [
                {"value": value, "label": label}
                for value, label in zip(values, labels, strict=True)
            ],
        }
    except (KeyError, TypeError, ValueError) as exc:
        # Not a question about allowing the call: nothing we could show.
        raise GmailMcpError("down", "unknown question") from exc


def _tool_error(result: dict[str, Any], text: str) -> GmailMcpError:
    error = (result.get("_meta") or {}).get("google.com/error") or {}
    reasons = {d.get("reason") for d in error.get("details") or [] if isinstance(d, dict)}
    if "UserDeniedAction" in reasons:
        return GmailMcpError("denied")
    if "AdminPolicyBlock" in reasons:
        return GmailMcpError("blocked")
    if error.get("status") == "RESOURCE_EXHAUSTED":
        return GmailMcpError("quota")
    return GmailMcpError("tool", text[:300])


__all__ = ["PROTOCOL", "URL", "GmailMcpError", "call_tool"]
