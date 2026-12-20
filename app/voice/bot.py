"""One call with the voice AI: WebRTC with Meta, Gemini Live, two tools.

Pipecat runs the pipeline (audio from Meta → Gemini Live → audio to Meta).
Gemini hears and speaks natively, so there is no separate speech-to-text or
text-to-speech step. Its tools act through :mod:`app.domains.calls.voice`:

* ``derivar_a_persona`` — the customer wants a person (handoff with notice).
  When the inbox passes calls live and it is open, the AI says so, and once
  it finished saying it the call goes to :mod:`app.voice.bridge`: the
  customer waits on hold while it rings for the agents, and whoever picks
  up talks with them through this process (WhatsApp has no "transfer").
* ``terminar_llamada`` — the conversation is over: hang up after the goodbye

When the call ends, what was said and the tokens it used go back to the
call (:func:`app.domains.calls.voice.ai_call_over`).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    LLMRunFrame,
    MetricsFrame,
    TranscriptionFrame,
    TTSTextFrame,
)
from pipecat.metrics.metrics import LLMUsageMetricsData
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.connection import IceServer, SmallWebRTCConnection
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.domains.calls import voice as calls_voice
from app.voice.bridge import Bridge

log = logging.getLogger(__name__)

# Latin American Spanish; the instructions ask for rioplatense.
LANGUAGE = "es-US"
# Gemini bills every second it speaks (~25 audio tokens a second), and the
# Live models ramble (4 Live ~50 % more than 3.8). The instructions ask for
# one or two sentences; this caps a runaway turn at ~40 s.
MAX_REPLY_TOKENS = 1000
# Let the goodbye finish playing before hanging up: wait until the AI has
# been quiet this long (it often calls the tool mid-sentence), at most
# HANGUP_MAX_WAIT_SECONDS, then this much more for the audio still queued.
HANGUP_QUIET_SECONDS = 1.0
HANGUP_MAX_WAIT_SECONDS = 15.0
HANGUP_DELAY_SECONDS = 1.5
# The AI said goodbye but didn't use terminar_llamada (test call 25,
# 2026-12-04): hang up once the customer stayed quiet this long after it.
GOODBYE_SILENCE_SECONDS = 4.0
_GOODBYE = re.compile(
    r"(que tengas|que est[eé]s|buen d[ií]a|buenas tardes|buenas noches|hasta luego|"
    r"hasta pronto|chau|adi[oó]s|un placer)",
    re.IGNORECASE,
)
# Before passing the call on: how long the AI may take to say it does.
TRANSFER_LINE_MAX_SECONDS = 12.0
# STUN only helps behind NAT; a server with a public IP answers with its own
# address and skips the wait for the STUN reply. ``VOICE_STUN_URLS``
# (comma separated) turns it on, e.g. ``stun:stun.l.google.com:19302``.
ICE_SERVERS = [
    IceServer(urls=url.strip())
    for url in os.environ.get("VOICE_STUN_URLS", "").split(",")
    if url.strip()
]

HANDOFF = FunctionSchema(
    name="derivar_a_persona",
    description=(
        "El cliente pide hablar con una persona, o el tema necesita a alguien del equipo. "
        "Deja la conversación a una persona con el motivo y un resumen."
    ),
    properties={
        "motivo": {"type": "string", "description": "Por qué necesita una persona, en una frase."},
        "resumen": {
            "type": "string",
            "description": "Lo que pidió el cliente y lo que ya se le dijo, en 2 a 4 frases.",
        },
        "el_cliente_se_va": {
            "type": "boolean",
            "description": (
                "true si el cliente ya se despidió o pidió cortar: no se lo pasa en vivo, "
                "una persona lo contacta después por WhatsApp."
            ),
        },
    },
    required=["motivo", "resumen"],
)
HANGUP = FunctionSchema(
    name="terminar_llamada",
    description="La conversación terminó y ya te despediste: corta la llamada.",
    properties={},
    required=[],
)


async def goodbye_said(notes: Any, asked_at: float, *, step: float = 0.1) -> None:
    """Return once the AI has been quiet for ``HANGUP_QUIET_SECONDS``, or
    ``HANGUP_MAX_WAIT_SECONDS`` after ``asked_at``. A fixed wait cut the
    goodbye short when the AI called terminar_llamada mid-sentence."""
    quiet_since = asked_at if not notes.speaking else None
    while time.monotonic() - asked_at < HANGUP_MAX_WAIT_SECONDS:
        if notes.speaking:
            quiet_since = None
        elif quiet_since is None:
            quiet_since = time.monotonic()
        elif time.monotonic() - quiet_since >= HANGUP_QUIET_SECONDS:
            return
        await asyncio.sleep(step)


def said_goodbye(turn: str) -> bool:
    """Whether the AI's turn ends in a goodbye, not in a question."""
    tail = turn.strip()[-160:]
    return bool(tail) and "?" not in tail and bool(_GOODBYE.search(tail))


def business_tools(specs: list[dict[str, Any]]) -> list[FunctionSchema]:
    """The Agenda and CRM tools the backend sent (``calls.voice.tool_specs``),
    for Gemini; the backend's code runs them (``calls.voice.run_tool``)."""
    out = []
    for spec in specs:
        name = str(spec.get("name") or "")
        if name not in calls_voice.VOICE_TOOLS:
            continue
        parameters = spec.get("parameters") or {}
        out.append(
            FunctionSchema(
                name=name,
                description=str(spec.get("description") or ""),
                properties=dict(parameters.get("properties") or {}),
                required=list(parameters.get("required") or []),
            )
        )
    return out


def whatsapp_sdp(sdp: str) -> str:
    """Meta only takes SHA-256 fingerprints."""
    lines = [
        line
        for line in sdp.splitlines()
        if not (line.startswith("a=fingerprint:") and not line.startswith("a=fingerprint:sha-256"))
    ]
    return "\r\n".join(lines) + "\r\n"


def _kickoff(opening: str) -> str:
    """The turn that starts the call. Without the exact words the model
    answers the note itself ("Entendido…") before greeting (staging,
    2026-11-26)."""
    if not opening:
        return "(La llamada acaba de conectarse. Saludá al cliente.)"
    return (
        "(La llamada acaba de conectarse. Tu primera frase, sin agregar nada antes, es "
        f"exactamente: «{opening}». Después preguntá en qué podés ayudar.)"
    )


class LiveModel(GeminiLiveLLMService):
    """Gemini Live, speaking first with every model we use.

    From Gemini 3 on, the AI doesn't answer what it was told at the start
    until it also gets something in real time. Pipecat 1.17 sends that only
    to the 3.x models, so ``gemini-4-live`` waited, silent, for the customer
    to speak."""

    @property
    def _is_gemini_3(self) -> bool:
        version = self._gemini_version
        return version is not None and version[0] >= 3


class _Notes(BaseObserver):
    """What was said (by turns) and the tokens used."""

    def __init__(self) -> None:
        super().__init__(observe_every_push=False)
        self.speaking = False
        self.stopped_speaking_at = 0.0
        self.connected_at: float | None = None
        # When the AI finished a turn that was a goodbye; the customer
        # speaking again clears it.
        self.goodbye_at: float | None = None
        self.segments: list[dict[str, Any]] = []
        # save_contact_details stored an email during the call.
        self.email_saved = False
        self.usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "input_audio_tokens": 0,
            "output_audio_tokens": 0,
        }

    def _say(self, speaker: str, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if self.segments and self.segments[-1]["speaker"] == speaker:
            self.segments[-1]["text"] += " " + text
        else:
            self.segments.append({"speaker": speaker, "text": text})

    async def on_push_frame(self, data: FramePushed) -> None:
        frame = data.frame
        if isinstance(frame, BotStartedSpeakingFrame):
            self.speaking = True
            self.goodbye_at = None
        elif isinstance(frame, BotStoppedSpeakingFrame):
            self.speaking = False
            self.stopped_speaking_at = time.monotonic()
            last = self.segments[-1] if self.segments else {}
            if last.get("speaker") == "business" and said_goodbye(last["text"]):
                self.goodbye_at = self.stopped_speaking_at
        elif isinstance(frame, TranscriptionFrame):
            self._say("customer", frame.text)
            self.goodbye_at = None
        elif isinstance(frame, TTSTextFrame):
            self._say("business", frame.text)
        elif isinstance(frame, MetricsFrame):
            for item in frame.data:
                if isinstance(item, LLMUsageMetricsData):
                    tokens = item.value
                    self.usage["input_tokens"] += tokens.prompt_tokens or 0
                    self.usage["output_tokens"] += tokens.completion_tokens or 0
                    self.usage["cached_tokens"] += tokens.cache_read_input_tokens or 0
                    self.usage["input_audio_tokens"] += tokens.input_audio_tokens or 0
                    self.usage["output_audio_tokens"] += tokens.output_audio_tokens or 0


@dataclass
class VoiceCall:
    provider_call_id: str
    sdp_answer: str
    connection: SmallWebRTCConnection
    worker: PipelineWorker
    on_done: Callable[[], Any]
    runner_task: asyncio.Task[None] | None = None
    background: set[asyncio.Task[Any]] = field(default_factory=set)
    # Passed to a person: Meta's connection outlives the AI's pipeline.
    bridge: Bridge | None = None
    # The AI said it passes the call on: no hanging up from here.
    passing_on: bool = False
    # The conversation already went to a person (derivar_a_persona).
    handed_off: bool = False
    hanging_up: bool = False
    done: bool = False

    def spawn(self, coro: Any) -> None:
        task = asyncio.ensure_future(coro)
        self.background.add(task)
        task.add_done_callback(self.background.discard)

    async def start_transfer(self) -> str:
        """Put the customer on hold, stop the AI, and return the offer the
        agents' browsers answer. Meta's connection stays up."""

        async def keep_open() -> None:
            # Pipecat closes its connection when its pipeline stops; this
            # one now belongs to the bridge.
            return None

        self.connection.disconnect = keep_open  # type: ignore[method-assign]
        self.bridge = Bridge(
            meta_pc=self.connection.pc,
            replace_track=self.connection.replace_audio_track,
            on_end=self._bridge_over,
        )
        offer = await self.bridge.offer()
        with contextlib.suppress(Exception):
            await self.worker.cancel()
        return offer

    async def _bridge_over(self, why: str) -> None:
        await _in_session(
            calls_voice.transfer_over,
            provider_call_id=self.provider_call_id,
            customer_left=why == "customer_left",
        )
        await self.stop()

    async def stop(self) -> None:
        with contextlib.suppress(Exception):
            await self.worker.cancel()
        if self.bridge is not None:
            await self.bridge.close()
        else:
            with contextlib.suppress(Exception):
                await self.connection.disconnect()
        if not self.done:
            self.done = True
            self.on_done()


async def _in_session(action: Callable[..., Any], **kwargs: Any) -> Any:
    async with get_session_factory()() as session:
        try:
            result = await action(session, **kwargs)
            await session.commit()
            return result
        except Exception:
            await session.rollback()
            log.exception("voice.db_failed action=%s", getattr(action, "__name__", action))
            return None


async def start_call(
    *,
    provider_call_id: str,
    sdp_offer: str,
    instructions: str,
    opening: str,
    opening_delay: float = 0,
    voice: str,
    model: str,
    on_done: Callable[[], Any],
    tools: list[dict[str, Any]] | None = None,
    can_hand_off: bool = True,
) -> VoiceCall:
    """Answer Meta's offer and start talking once the audio connects."""
    connection = SmallWebRTCConnection(ICE_SERVERS)
    await connection.initialize(sdp=sdp_offer, type="offer")
    answer = connection.get_answer() or {}
    sdp_answer = whatsapp_sdp(str(answer.get("sdp") or ""))

    transport = SmallWebRTCTransport(
        connection, TransportParams(audio_in_enabled=True, audio_out_enabled=True)
    )
    extra = business_tools(tools or [])
    llm = LiveModel(
        api_key=get_settings().gemini_api_key,
        settings=LiveModel.Settings(
            model=model if model.startswith("models/") else f"models/{model}",
            voice=voice,
            language=LANGUAGE,
            system_instruction=instructions,
            max_tokens=MAX_REPLY_TOKENS,
        ),
        tools=ToolsSchema(standard_tools=[*([HANDOFF] if can_hand_off else []), HANGUP, *extra]),
    )
    context = LLMContext(messages=[{"role": "user", "content": _kickoff(opening)}])
    aggregators = LLMContextAggregatorPair(context)
    pipeline = Pipeline(
        [transport.input(), aggregators.user(), llm, transport.output(), aggregators.assistant()]
    )
    notes = _Notes()
    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        observers=[notes],
    )
    call = VoiceCall(
        provider_call_id=provider_call_id,
        sdp_answer=sdp_answer,
        connection=connection,
        worker=worker,
        on_done=on_done,
    )

    async def handoff(params: FunctionCallParams) -> None:
        done = await _in_session(
            calls_voice.ai_handoff,
            provider_call_id=provider_call_id,
            reason=str(params.arguments.get("motivo") or ""),
            summary=str(params.arguments.get("resumen") or ""),
        )
        call.handed_off = call.handed_off or bool(done)
        # Someone already saying goodbye isn't put on hold for a person.
        leaving = params.arguments.get("el_cliente_se_va") is True
        live = (
            bool(done)
            and not leaving
            and bool(
                await _in_session(calls_voice.transfer_plan, provider_call_id=provider_call_id)
            )
        )
        asked_at = time.monotonic()
        await params.result_callback(
            {
                "ok": bool(done),
                "pase_en_vivo": live,
                "decile_al_cliente": calls_voice.handoff_words(live),
            }
        )
        if live:
            call.passing_on = True
            call.spawn(pass_on(asked_at))

    async def pass_on(asked_at: float) -> None:
        """Once the AI said it passes the call on: hold, ring the agents,
        and give up if nobody takes it in time."""
        deadline = asked_at + TRANSFER_LINE_MAX_SECONDS
        while time.monotonic() < deadline:
            if notes.stopped_speaking_at > asked_at and not notes.speaking:
                break
            await asyncio.sleep(0.1)
        try:
            offer = await call.start_transfer()
        except Exception:
            log.exception("voice.transfer.failed provider_call_id=%s", provider_call_id)
            await _in_session(calls_voice.transfer_unanswered, provider_call_id=provider_call_id)
            await call.stop()
            return
        if not await _in_session(
            calls_voice.transfer_waiting, provider_call_id=provider_call_id, offer=offer
        ):
            await _in_session(calls_voice.transfer_unanswered, provider_call_id=provider_call_id)
            await call.stop()
            return
        log.info("voice.transfer.ringing provider_call_id=%s", provider_call_id)
        await asyncio.sleep(calls_voice.TRANSFER_WAIT_SECONDS)
        bridge = call.bridge
        if bridge is not None and not bridge.live and bridge.answered:
            # Somebody took it: give their browser a moment to connect.
            await asyncio.sleep(calls_voice.TRANSFER_CONNECT_SECONDS)
        if call.done or (bridge is not None and bridge.live):
            return
        log.info("voice.transfer.unanswered provider_call_id=%s", provider_call_id)
        await _in_session(calls_voice.transfer_unanswered, provider_call_id=provider_call_id)
        await call.stop()

    async def hang_up(*, wait: bool) -> None:
        if call.hanging_up:
            return
        call.hanging_up = True
        if wait:
            await goodbye_said(notes, time.monotonic())
            await asyncio.sleep(HANGUP_DELAY_SECONDS)
        if call.passing_on:
            return  # a person takes it from here
        await _in_session(calls_voice.ai_hangup, provider_call_id=provider_call_id)
        await call.stop()

    async def hangup(params: FunctionCallParams) -> None:
        await params.result_callback({"ok": True})
        call.spawn(hang_up(wait=True))

    async def watch_goodbye() -> None:
        """Hang up after a goodbye the customer didn't answer, in case the
        AI forgot terminar_llamada."""
        while not call.done and not call.hanging_up:
            at = notes.goodbye_at
            if (
                at is not None
                and not notes.speaking
                and not call.passing_on
                and time.monotonic() - at >= GOODBYE_SILENCE_SECONDS
            ):
                log.info("voice.goodbye_hangup provider_call_id=%s", provider_call_id)
                await hang_up(wait=False)
                return
            await asyncio.sleep(0.25)

    async def business(params: FunctionCallParams) -> None:
        result = await _in_session(
            calls_voice.run_tool,
            provider_call_id=provider_call_id,
            name=params.function_name,
            arguments=dict(params.arguments or {}),
        )
        if (
            params.function_name == "save_contact_details"
            and isinstance(result, dict)
            and result.get("saved")
            and result.get("email")
        ):
            notes.email_saved = True
        await params.result_callback(
            result if isinstance(result, dict) else {"error": "No se pudo hacer."}
        )

    llm.register_function("derivar_a_persona", handoff)
    llm.register_function("terminar_llamada", hangup)
    for schema in extra:
        llm.register_function(schema.name, business)

    @transport.event_handler("on_client_connected")
    async def _connected(_transport: Any, _client: Any) -> None:
        notes.connected_at = time.monotonic()
        call.spawn(watch_goodbye())
        if opening_delay:
            # Meta is reading its recording notice to both sides.
            await asyncio.sleep(opening_delay)
        await worker.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def _disconnected(_transport: Any, _client: Any) -> None:
        if call.bridge is None:
            await worker.cancel()

    async def run() -> None:
        try:
            await PipelineRunner(handle_sigint=False).run(worker)
        except Exception:
            log.exception("voice.call.crashed provider_call_id=%s", provider_call_id)
        finally:
            usage = dict(notes.usage)
            if notes.connected_at is not None:
                usage["audio_seconds"] = max(1, round(time.monotonic() - notes.connected_at))
            await _in_session(
                calls_voice.ai_call_over,
                provider_call_id=provider_call_id,
                model=model,
                usage=usage,
                segments=list(notes.segments),
            )
            email = None if notes.email_saved else calls_voice.confirmed_email(notes.segments)
            if email:
                # The customer confirmed it and the AI never saved it.
                await _in_session(
                    calls_voice.save_confirmed_email,
                    provider_call_id=provider_call_id,
                    email=email,
                )
            if (
                can_hand_off
                and not call.handed_off
                and calls_voice.promised_a_person(notes.segments)
            ):
                # It told the customer somebody will get in touch but never
                # handed over: without this, nobody would know.
                await _in_session(
                    calls_voice.ai_handoff,
                    provider_call_id=provider_call_id,
                    reason="La IA le dijo al cliente que una persona lo va a contactar.",
                    summary=calls_voice.last_lines(notes.segments),
                )
            log.info(
                "voice.call.over provider_call_id=%s turns=%s passed_on=%s",
                provider_call_id,
                len(notes.segments),
                call.bridge is not None,
            )
            # Passed to a person: the bridge keeps the call and ends it.
            if call.bridge is None:
                await call.stop()

    call.runner_task = asyncio.create_task(run())
    return call
