"""The voice process's HTTP side, for the API only (localhost, bearer token).

* ``POST /calls``              — a call the AI answers: Meta's offer and the
  AI's instructions in, our WebRTC answer out (``sdp_answer``)
* ``POST /calls/{id}/agent``   — an agent's browser answer for a call the
  AI passes on: joins them to the customer on hold
* ``POST /calls/{id}/end``     — drop a call (Meta ended it, or it failed)
* ``GET  /health``             — calls under way
"""

from __future__ import annotations

import hmac
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.after_commit import drain
from app.core.config import get_settings
from app.core.models_registry import import_all_models
from app.domains.calls import voice as calls_voice
from app.voice.bot import VoiceCall, start_call

# The tools write calls, messages and usage: every mapper must be known,
# as in the worker.
import_all_models()

log = logging.getLogger(__name__)

# Each call holds a WebRTC stream and a session with the AI.
MAX_CALLS = int(os.environ.get("VOICE_MAX_CALLS", "4"))


async def _installation_settings(*, force: bool) -> None:
    """The settings saved in Ajustes → Instalación (the keys, the model)
    override the environment, as in the API and the worker."""
    from app.core.db import get_session_factory
    from app.domains.installation.service import apply_overlay, refresh_if_stale

    try:
        async with get_session_factory()() as session:
            if force:
                await apply_overlay(session)
            else:
                await refresh_if_stale(session)
    except Exception as exc:  # noqa: BLE001 — keep what was loaded last
        log.warning("voice.installation_settings_failed error=%s", type(exc).__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await _installation_settings(force=True)
    yield
    await drain()


app = FastAPI(
    title="AloStudio voice", docs_url=None, redoc_url=None, openapi_url=None, lifespan=_lifespan
)
_calls: dict[str, VoiceCall] = {}


class CallSpec(BaseModel):
    call_id: int
    provider_call_id: str = Field(min_length=1, max_length=256)
    account_id: int
    sdp_offer: str = Field(min_length=10, max_length=20000)
    instructions: str = Field(min_length=1, max_length=200_000)
    # What the model that runs Muse's tools is told.
    helper: str = Field(default="", max_length=200_000)
    voice: str = Field(min_length=1, max_length=32)
    model: str = Field(min_length=1, max_length=128)
    # What the AI says first, word for word (greeting and the AI notice).
    opening: str = Field(default="", max_length=1000)
    # Seconds to let Meta's recording notice play before greeting.
    opening_delay: float = Field(default=0, ge=0, le=20)
    # Agenda and CRM tools the inbox allows: ``{name, description, parameters}``.
    tools: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    # Whether the AI may leave the conversation to a person.
    handoff: bool = True
    # From the website's chat (F22), and how long it may last.
    web: bool = False
    max_seconds: int | None = Field(default=None, ge=1, le=3600)
    # USD of AI the account has left: the call ends before using it up.
    max_usd: float | None = Field(default=None, ge=0)


class AgentAnswer(BaseModel):
    sdp: str = Field(min_length=10, max_length=20000)


def _auth(authorization: Annotated[str | None, Header()] = None) -> None:
    token = get_settings().voice_service_token
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise HTTPException(status_code=401)


@app.post("/calls", dependencies=[Depends(_auth)])
async def create_call(spec: CallSpec) -> dict[str, str]:
    if spec.provider_call_id in _calls:
        raise HTTPException(status_code=409)
    if len(_calls) >= MAX_CALLS:
        raise HTTPException(status_code=503)
    await _installation_settings(force=False)
    if not calls_voice.api_key(spec.model):
        raise HTTPException(status_code=503)
    call = await start_call(
        provider_call_id=spec.provider_call_id,
        sdp_offer=spec.sdp_offer,
        instructions=spec.instructions,
        opening=spec.opening,
        opening_delay=spec.opening_delay,
        voice=spec.voice,
        model=spec.model,
        tools=spec.tools,
        can_hand_off=spec.handoff,
        helper=spec.helper,
        web=spec.web,
        max_seconds=spec.max_seconds,
        max_usd=spec.max_usd,
        on_done=lambda: _calls.pop(spec.provider_call_id, None),
    )
    _calls[spec.provider_call_id] = call
    log.info("voice.call.started call_id=%s", spec.call_id)
    return {"sdp_answer": call.sdp_answer}


@app.post("/calls/{provider_call_id}/agent", dependencies=[Depends(_auth)])
async def agent_answer(provider_call_id: str, body: AgentAnswer) -> dict[str, Any]:
    call = _calls.get(provider_call_id)
    if call is None or call.bridge is None:
        raise HTTPException(status_code=404)
    try:
        next_offer = await call.bridge.answer(body.sdp)
    except RuntimeError as exc:
        raise HTTPException(status_code=409) from exc
    if next_offer is not None:
        log.info("voice.transfer.agent_not_connected provider_call_id=%s", provider_call_id)
        return {"ok": False, "sdp_offer": next_offer}
    log.info("voice.transfer.agent_answered provider_call_id=%s", provider_call_id)
    return {"ok": True}


@app.post("/calls/{provider_call_id}/end", dependencies=[Depends(_auth)])
async def end_call(provider_call_id: str) -> dict[str, bool]:
    call = _calls.get(provider_call_id)
    if call is not None:
        await call.stop()
    return {"ok": call is not None}


@app.get("/health")
async def health() -> dict[str, int]:
    return {"calls": len(_calls), "max_calls": MAX_CALLS}
