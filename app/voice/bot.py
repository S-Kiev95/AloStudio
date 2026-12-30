"""One call with the voice AI: WebRTC with Meta, Gemini Live or Muse, two tools.

Pipecat runs the pipeline (audio from Meta → the AI → audio to Meta). The AI
is Google's Gemini Live or Meta's Muse, by the model's name. Both hear and
speak natively, so there is no separate speech-to-text or text-to-speech
step. Their tools act through :mod:`app.domains.calls.voice`:

* ``derivar_a_persona`` — the customer wants a person (handoff with notice).
  When the inbox passes calls live and it is open, the AI says so, and once
  it finished saying it the call goes to :mod:`app.voice.bridge`: the
  customer waits on hold while it rings for the agents, and whoever picks
  up talks with them through this process (WhatsApp has no "transfer").
* ``terminar_llamada`` — the conversation is over: hang up after the goodbye.
  Only Gemini has it: a second model runs Muse's tools and Muse then says
  what it answered, so it would say goodbye twice. With Muse the call ends
  when the customer stays quiet after the goodbye.

An AI that stops answering (no balance left, a refused key, an outage) leaves
the call to the team, instead of the customer on silence.

When the call ends, what was said and the tokens it used go back to the
call (:func:`app.domains.calls.voice.ai_call_over`).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from google.genai.errors import APIError
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    ErrorFrame,
    InterimTranscriptionFrame,
    LLMFullResponseStartFrame,
    LLMMessagesAppendFrame,
    LLMRunFrame,
    MetricsFrame,
    ProposedUserStoppedSpeakingFrame,
    TranscriptionFrame,
    TTSTextFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.metrics.metrics import LLMTokenUsage, LLMUsageMetricsData
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.services.meta.realtime.llm import (
    META_REALTIME_WS_URL,
    MetaRealtimeLLMService,
    ResponsesDelegation,
)
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.turns.user_start import ExternalUserTurnStartStrategy
from pipecat.turns.user_stop import ExternalUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.utils.errors import ErrorCategory
from websockets.exceptions import ConnectionClosed

from app.core.db import get_session_factory
from app.domains.calls import voice as calls_voice
from app.voice.bridge import ICE_SERVERS, Bridge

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
# Only what nobody says halfway through: «hace falta que tengas la cédula» goes on.
_GOODBYE = re.compile(
    r"\bcha[ou]\b|\badi[oó]s\b"
    r"|\bhasta (?:luego|pronto|la pr[oó]xima)(?=[.,;!]|\s*$)"
    r"|\bque (?:teng|pas)[ae]s? (?:una? )?(?:muy )?"
    r"(?:buena?|lind[oa]|hermos[oa]|excelente|gran|feliz) "
    r"(?:d[ií]a|tarde|noche|semana|fin de semana|finde|jornada|resto)\b"
    r"|\bque (?:est[eé]s?|andes?|(?:te|le) vaya) (?:muy )?bien(?=[.,;!]|\s*$)"
    r"|\b(?:fue|ha sido) un placer\b",
    re.IGNORECASE,
)
# Said on arriving too: a goodbye only closing the turn, and with no «hola».
_GOOD_DAY = re.compile(
    r"(?:^|[.,;!¡]\s*|\by )(?:muy )?"
    r"(?:buen d[ií]a|buenas (?:tardes|noches)|buen fin de semana)\W*$",
    re.IGNORECASE,
)
# Before passing the call on: how long the AI may take to say it does.
TRANSFER_LINE_MAX_SECONDS = 12.0
# Muse says something short while its helper works («dejame que lo miro»):
# after this long quiet, nothing else is coming.
FILLER_QUIET_SECONDS = 3.0
# An AI that stopped answering: nothing said this long after it had to
# greet, or an error and then this long without answering the customer.
FIRST_WORD_MAX_SECONDS = 15.0
ANSWER_MAX_SECONDS = 8.0
AI_DOWN = "La IA de voz dejó de responder durante la llamada."
# A call with a time limit (the website's chat): how long before its end the
# AI is told to say goodbye, and how long the browser has to connect.
WRAP_UP_SECONDS = 25.0
# What the goodbye at the end of the account's AI money may cost.
WRAP_UP_USD = 0.02
MONEY_CHECK_SECONDS = 1.0
CONNECT_MAX_SECONDS = 20.0
TIME_IS_UP = (
    "(Se termina el tiempo de la llamada. Decile ahora a la persona, en una sola frase, que se "
    "terminó el tiempo para hablar, que puede seguir por escrito en este mismo chat, y chau.)"
)
META_URL = META_REALTIME_WS_URL
# A session with Gemini that lasted this long worked: dropping it isn't one
# more failure in a row, of the three Pipecat takes.
SESSION_WORKED_SECONDS = 3.0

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
        "quiere_comprar": {
            "type": "string",
            "description": (
                "Si quiere anotarse, comprar o contratar algo: qué, en pocas palabras. Queda "
                "como oportunidad en el CRM."
            ),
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
    ending = turn.strip()[-160:].rpartition("?")[2]
    if _GOODBYE.search(ending):
        return True
    return "hola" not in ending.lower() and bool(_GOOD_DAY.search(ending))


def business_tools(specs: list[dict[str, Any]]) -> list[FunctionSchema]:
    """The Agenda and CRM tools the backend sent (``calls.voice.tool_specs``),
    for the AI; the backend's code runs them (``calls.voice.run_tool``)."""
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


def _go_on(last_words: str, opening: str) -> str:
    """What the AI is told after a cut that left somebody without an answer."""
    if not last_words:
        return _kickoff(opening)
    return (
        "(La conexión se cortó un instante. Lo último que llegaste a decir fue: "
        f"«{last_words[-300:]}». Si te quedó una frase a medias, terminala sin repetir lo ya "
        "dicho; si la persona te había hablado, pedile en una frase que lo repita. No saludes "
        "de nuevo.)"
    )


class GeminiModel(GeminiLiveLLMService):
    """Gemini, through the sessions Google drops: about one in eight within
    45 s (staging, 2026-12-22), sometimes twice in ten seconds."""

    # What to tell the new session, if somebody was left waiting.
    after_cut: Callable[[bool], str]
    _cut: bool | None = None

    async def _handle_send_error(self, error: Exception) -> None:
        """The customer's audio meets the closed session before the receiving
        side does. Pipecat gives the AI up there; the other side is about to
        open a new session."""
        if not isinstance(error, ConnectionClosed):
            await super()._handle_send_error(error)

    async def _handle_connection_lost(self, error: Exception) -> None:
        # Whether it was in the middle of a sentence.
        self._cut = self._cut or self._bot_is_responding
        # For ``watch_answers``, in case nobody answers.
        await self.push_error("Gemini dropped the session", category=ErrorCategory.SERVER)
        await super()._handle_connection_lost(error)

    async def _handle_connection_error(self, error: Exception) -> bool:
        if (
            self._session is not None
            and self._connection_start_time
            and time.time() - self._connection_start_time >= SESSION_WORKED_SECONDS
        ):
            self._consecutive_failures = 0
        if isinstance(error, APIError) and "already connected" in str(error):
            # Google still holds the session it dropped: another one, with
            # what was said so far.
            self._session_resumption_handle = None
        return await super()._handle_connection_error(error)

    async def _handle_session_ready(self, session: Any) -> None:
        await super()._handle_session_ready(session)
        cut, self._cut = self._cut, None
        # Without a context nobody asked it to speak yet.
        if cut is None or not self._context:
            return
        words = self.after_cut(cut)
        if words:
            # Dropped again already: the receiving side opens another.
            with contextlib.suppress(ConnectionClosed):
                await session.send_realtime_input(text=words)


class MuseModel(MetaRealtimeLLMService):
    """Muse, counting the tokens Meta bills: those of the model that runs its
    tools. The voice is billed by the minute, so its own don't count."""

    # Puts what the customer just said in the conversation, and returns it.
    customer_words: Callable[[], Awaitable[str]]

    async def _handle_interruptions(self, _: Any) -> None:
        """The customer talking over the AI doesn't stop a tool halfway.
        (Registering it with ``cancel_on_interruption=False`` would, but it
        also adds Pipecat's own rules, in English, to the instructions.)"""

    async def _handle_session_closed(self, websocket: Any) -> None:
        """Meta dropped the session: the next one answers what this one left
        unanswered. It didn't hear a turn the customer was in, so that one
        ends here; the error is for ``watch_answers``, in case nobody
        answers."""
        if await self.customer_words() or self._response_active:
            self._response_pending = True
        await self.broadcast_frame(ProposedUserStoppedSpeakingFrame)
        await self.push_error("Meta closed the session", category=ErrorCategory.SERVER)
        await super()._handle_session_closed(websocket)

    async def start_llm_usage_metrics(self, tokens: LLMTokenUsage) -> None:
        return None

    async def _handle_delegation_response_done(self, event: Any) -> None:
        await super()._handle_delegation_response_done(event)
        if event.usage is not None:
            await super().start_llm_usage_metrics(
                LLMTokenUsage(
                    prompt_tokens=event.usage.input_tokens or 0,
                    completion_tokens=event.usage.output_tokens or 0,
                    total_tokens=event.usage.total_tokens or 0,
                )
            )


def _build_ai(
    *,
    model: str,
    voice: str,
    instructions: str,
    helper: str,
    opening: str,
    tools: list[FunctionSchema],
) -> tuple[GeminiModel | MuseModel, LLMContext]:
    """The AI that takes the call, and the turn that makes it speak first."""
    schema = ToolsSchema(standard_tools=tools)
    if calls_voice.provider_of(model) == calls_voice.META:
        muse = MuseModel(
            api_key=calls_voice.api_key(model),
            url=META_URL,
            settings=MuseModel.Settings(model=model, voice=voice, system_instruction=instructions),
            # Ember thinks as long as it can unless told otherwise.
            delegation=ResponsesDelegation(
                model=calls_voice.META_HELPER_MODEL,
                instructions=helper or None,
                reasoning_effort="low",
            )
            if tools
            else None,
        )
        return muse, LLMContext(
            messages=[{"role": "developer", "content": _kickoff(opening)}], tools=schema
        )
    gemini = GeminiModel(
        api_key=calls_voice.api_key(model),
        settings=GeminiModel.Settings(
            model=model if model.startswith("models/") else f"models/{model}",
            voice=voice,
            language=LANGUAGE,
            system_instruction=instructions,
            max_tokens=MAX_REPLY_TOKENS,
        ),
        tools=schema,
    )
    return gemini, LLMContext(messages=[{"role": "user", "content": _kickoff(opening)}])


class _Notes(BaseObserver):
    """What was said (by turns) and the tokens used. ``pieces``: the AI's words
    come cut anywhere, with their own spaces (Muse)."""

    def __init__(self, *, pieces: bool = False) -> None:
        super().__init__(observe_every_push=False)
        self._pieces = pieces
        # Muse says when the customer starts and stops talking; Gemini doesn't.
        self._customer_turn: dict[str, Any] | None = None
        self._customer_began_at = 0.0
        self.customer_speaking = False
        self.customer_at = 0.0
        self.speaking = False
        self.ever_spoke = False
        self.stopped_speaking_at = 0.0
        # Muse's words come before its voice says them.
        self.words_at = 0.0
        # The AI's last failure, until it speaks again.
        self.failed_at: float | None = None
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

    def _add_piece(self, text: str) -> None:
        self.words_at = time.monotonic()
        if self.segments and self.segments[-1]["speaker"] == "business":
            self.segments[-1]["text"] += text
        else:
            self.segments.append({"speaker": "business", "text": text})

    def lines(self) -> list[dict[str, Any]]:
        """What was said, by turns: without the turns nobody said a word in, and
        with what the same side said in a row together."""
        out: list[dict[str, Any]] = []
        for segment in self.segments:
            text = " ".join(segment["text"].split())
            if not text:
                continue
            if out and out[-1]["speaker"] == segment["speaker"]:
                out[-1]["text"] += " " + text
            else:
                out.append({"speaker": segment["speaker"], "text": text})
        return out

    def said_last(self) -> str:
        """The AI's last turn, if nobody spoke after it."""
        lines = self.lines()
        return lines[-1]["text"] if lines and lines[-1]["speaker"] == "business" else ""

    def last_words(self) -> str:
        """The AI's last turn, whoever spoke after it."""
        said = [line["text"] for line in self.lines() if line["speaker"] == "business"]
        return said[-1] if said else ""

    @property
    def waiting(self) -> bool:
        """The customer was not greeted, or has no answer yet."""
        return not self.ever_spoke or (
            not self.speaking and self.customer_at > self.stopped_speaking_at
        )

    @property
    def stuck(self) -> bool:
        """The AI failed and the customer has been waiting for an answer."""
        return (
            self.failed_at is not None
            and not self.speaking
            and not self.customer_speaking
            and self.customer_at > self.stopped_speaking_at
            and time.monotonic() - max(self.failed_at, self.customer_at) >= ANSWER_MAX_SECONDS
        )

    async def on_push_frame(self, data: FramePushed) -> None:
        frame = data.frame
        if isinstance(frame, BotStartedSpeakingFrame):
            self.speaking = self.ever_spoke = True
            self.failed_at = None
            self.goodbye_at = None
        elif isinstance(frame, BotStoppedSpeakingFrame):
            self.speaking = False
            self.stopped_speaking_at = time.monotonic()
            if said_goodbye(self.said_last()):
                self.goodbye_at = self.stopped_speaking_at
        elif isinstance(frame, UserStartedSpeakingFrame):
            # Their words can come once the AI is already answering: keep
            # their place.
            self.customer_speaking = True
            self._customer_began_at = time.monotonic()
            self._customer_turn = {"speaker": "customer", "text": ""}
            self.segments.append(self._customer_turn)
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self.customer_speaking = False
            self.customer_at = time.monotonic()
        elif isinstance(frame, InterimTranscriptionFrame):
            self.customer_at = time.monotonic()
        elif isinstance(frame, TranscriptionFrame):
            if self._customer_turn is None:
                self.goodbye_at = None
                self.customer_at = time.monotonic()
                self._say("customer", frame.text)
            else:
                self._customer_turn["text"] += " " + frame.text
                if self._customer_began_at > (self.goodbye_at or 0):
                    self.goodbye_at = None
        elif isinstance(frame, LLMFullResponseStartFrame) and self._pieces:
            self._add_piece(" ")
        elif isinstance(frame, TTSTextFrame) and self._pieces:
            self._add_piece(frame.text)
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
    # That handoff left an opportunity for what the customer wants.
    request_kept: bool = False
    # Its time or its money is over: the AI is saying goodbye.
    ending: bool = False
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
    helper: str = "",
    web: bool = False,
    max_seconds: int | None = None,
    max_usd: float | None = None,
) -> VoiceCall:
    """Answer Meta's offer (or a visitor's browser's, ``web``) and start
    talking once the audio connects."""
    # Before opening the connection, which nobody would close if this fails.
    extra = business_tools(tools or [])
    muse = calls_voice.provider_of(model) == calls_voice.META
    llm, context = _build_ai(
        model=model,
        voice=voice,
        instructions=instructions,
        helper=helper,
        opening=opening,
        tools=[*([HANDOFF] if can_hand_off else []), *([] if muse else [HANGUP]), *extra],
    )
    connection = SmallWebRTCConnection(ICE_SERVERS)
    await connection.initialize(sdp=sdp_offer, type="offer")
    answer = connection.get_answer() or {}
    sdp_answer = whatsapp_sdp(str(answer.get("sdp") or ""))

    transport = SmallWebRTCTransport(
        connection, TransportParams(audio_in_enabled=True, audio_out_enabled=True)
    )
    # The AI hears the customer itself. Without this Pipecat would listen too,
    # and cut the AI off at any noise.
    aggregators = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            user_turn_strategies=UserTurnStrategies(
                start=[ExternalUserTurnStartStrategy()],
                stop=[ExternalUserTurnStopStrategy(wait_for_transcript=False)],
            )
        ),
    )
    if isinstance(llm, MuseModel):
        llm.customer_words = aggregators.user().push_aggregation
    pipeline = Pipeline(
        [transport.input(), aggregators.user(), llm, transport.output(), aggregators.assistant()]
    )
    notes = _Notes(pieces=muse)
    if isinstance(llm, GeminiModel):
        llm.after_cut = lambda cut: (
            _go_on(notes.last_words(), opening)
            if (cut or notes.waiting) and not call.hanging_up
            else ""
        )
    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        observers=[notes],
        # Events for a web client: WhatsApp has no channel for them.
        enable_rtvi=False,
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
        wants = str(params.arguments.get("quiere_comprar") or "").strip()
        if wants:
            call.request_kept = bool(
                await _in_session(
                    calls_voice.keep_request, provider_call_id=provider_call_id, title=wants
                )
            )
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
                "decile_al_cliente": calls_voice.handoff_words(live, web=web),
            }
        )
        if live:
            call.passing_on = True
            call.spawn(pass_on(asked_at))

    async def pass_on(asked_at: float) -> None:
        """Once the AI said it passes the call on, ring the team."""
        deadline = asked_at + TRANSFER_LINE_MAX_SECONDS
        while time.monotonic() < deadline:
            if notes.stopped_speaking_at > asked_at and not notes.speaking:
                quiet = time.monotonic() - notes.stopped_speaking_at
                if (
                    not muse
                    or quiet >= FILLER_QUIET_SECONDS
                    or (
                        notes.stopped_speaking_at >= notes.words_at
                        and calls_voice.promised_a_person(notes.lines()[-1:])
                    )
                ):
                    break
            await asyncio.sleep(0.1)
        await ring_team()

    async def ring_team() -> None:
        """Hold, ring the agents, and give up if nobody takes it in time."""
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
        bridge = call.bridge
        while bridge is not None and not (call.done or bridge.live):
            # Whoever takes it and can't connect starts the wait over: it
            # rings again for the rest.
            rung = time.monotonic() - bridge.ringing_since
            if rung >= calls_voice.TRANSFER_WAIT_SECONDS and not bridge.answering:
                log.info("voice.transfer.unanswered provider_call_id=%s", provider_call_id)
                await _in_session(
                    calls_voice.transfer_unanswered, provider_call_id=provider_call_id
                )
                await call.stop()
                return
            await asyncio.sleep(0.25)

    async def give_up(why: str) -> None:
        """The AI stopped answering: the call goes to the team, live if it is
        open, or as one nobody answered. A website's visitor calls again, or
        goes on in writing with the same AI."""
        if call.passing_on or call.hanging_up or call.done:
            return
        call.passing_on = True
        log.error("voice.ai_down provider_call_id=%s model=%s why=%s", provider_call_id, model, why)
        # Meta may still be confirming our answer: until then the call can't
        # go to anybody.
        for _ in range(20):
            if call.done:
                return
            if await _in_session(calls_voice.answered, provider_call_id=provider_call_id):
                break
            await asyncio.sleep(0.5)
        if web:
            await _in_session(calls_voice.transfer_unanswered, provider_call_id=provider_call_id)
            await call.stop()
            return
        done = await _in_session(
            calls_voice.ai_handoff,
            provider_call_id=provider_call_id,
            reason=AI_DOWN,
            summary=calls_voice.last_lines(notes.lines()),
        )
        call.handed_off = call.handed_off or bool(done)
        if can_hand_off and await _in_session(
            calls_voice.transfer_plan, provider_call_id=provider_call_id, ai_down=True
        ):
            await ring_team()
            return
        await _in_session(calls_voice.transfer_unanswered, provider_call_id=provider_call_id)
        await call.stop()

    async def watch_answers() -> None:
        """An AI that goes quiet without saying it can't go on."""
        asked_at = time.monotonic()
        while not (call.done or call.hanging_up or call.passing_on):
            if not notes.ever_spoke and time.monotonic() - asked_at >= FIRST_WORD_MAX_SECONDS:
                await give_up("no greeting")
            elif notes.stuck:
                await give_up("no answer after an error")
            await asyncio.sleep(0.25)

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

    async def time_limit(seconds: int) -> None:
        """The call ends at ``seconds`` whatever is being said; a little
        before, the AI is told to say goodbye."""
        # With little time left, the greeting goes first.
        wrap_up = min(WRAP_UP_SECONDS, seconds / 3)
        await asyncio.sleep(seconds - wrap_up)
        await end_in(wrap_up)

    async def money_limit(usd: float) -> None:
        """The call ends before the AI uses up what the account has left.
        Once a person has it, it costs no AI."""
        while not (call.done or call.hanging_up or call.passing_on):
            seconds = round(time.monotonic() - (notes.connected_at or time.monotonic()))
            cost = calls_voice.cost_of(model, {**notes.usage, "audio_seconds": seconds})
            if float(cost) >= usd - WRAP_UP_USD:
                log.info("voice.money_limit provider_call_id=%s", provider_call_id)
                await end_in(WRAP_UP_SECONDS)
                return
            await asyncio.sleep(MONEY_CHECK_SECONDS)

    async def end_in(seconds: float) -> None:
        """Tell the AI to say goodbye, and hang up at ``seconds``."""
        if call.ending or call.passing_on:
            return
        call.ending = True
        ends_at = time.monotonic() + seconds
        if not (call.done or call.hanging_up):
            await worker.queue_frames(
                [
                    # An instruction: Muse refuses a user's turn in writing.
                    LLMMessagesAppendFrame(
                        messages=[{"role": "developer", "content": TIME_IS_UP}], run_llm=True
                    )
                ]
            )
        await asyncio.sleep(max(0.0, ends_at - time.monotonic()))
        if call.done or call.passing_on:
            return
        log.info("voice.time_limit provider_call_id=%s", provider_call_id)
        call.hanging_up = True
        await _in_session(calls_voice.ai_hangup, provider_call_id=provider_call_id)
        await call.stop()

    async def connect_limit() -> None:
        """A browser that never connects (a network that blocks it) doesn't
        keep the line taken."""
        await asyncio.sleep(CONNECT_MAX_SECONDS)
        if notes.connected_at is None and not call.done:
            await call.stop()

    async def hangup(params: FunctionCallParams) -> None:
        await params.result_callback({"ok": True})
        call.spawn(hang_up(wait=True))

    async def watch_goodbye() -> None:
        """Hang up after a goodbye the customer didn't answer, in case the
        AI forgot terminar_llamada, or has none (Muse)."""
        while not call.done and not call.hanging_up:
            at = notes.goodbye_at
            if (
                at is not None
                and not notes.speaking
                and not notes.customer_speaking
                and not call.passing_on
                and time.monotonic() - max(at, notes.customer_at) >= GOODBYE_SILENCE_SECONDS
            ):
                log.info("voice.goodbye_hangup provider_call_id=%s", provider_call_id)
                await hang_up(wait=False)
                return
            await asyncio.sleep(0.25)

    async def business(params: FunctionCallParams) -> None:
        if params.function_name == "create_opportunity" and call.request_kept:
            # The same one, asked for twice.
            call.request_kept = False
            await params.result_callback({"created": True})
            return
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

    @llm.event_handler("on_error")
    async def _failed(_llm: Any, error: ErrorFrame) -> None:
        notes.failed_at = time.monotonic()

    @llm.event_handler("on_usable_changed")
    async def _usable(_llm: Any, usable: bool) -> None:
        if not usable:
            call.spawn(give_up("refused or gave up"))

    @transport.event_handler("on_client_connected")
    async def _connected(_transport: Any, _client: Any) -> None:
        notes.connected_at = time.monotonic()
        call.spawn(watch_goodbye())
        if max_seconds:
            call.spawn(time_limit(max_seconds))
        if max_usd is not None:
            call.spawn(money_limit(max_usd))
        if opening_delay:
            # Meta is reading its recording notice to both sides.
            await asyncio.sleep(opening_delay)
        await worker.queue_frames([LLMRunFrame()])
        call.spawn(watch_answers())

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
            segments = notes.lines()
            if notes.connected_at is not None:
                usage["audio_seconds"] = max(1, round(time.monotonic() - notes.connected_at))
            await _in_session(
                calls_voice.ai_call_over,
                provider_call_id=provider_call_id,
                model=model,
                usage=usage,
                segments=segments,
            )
            email = None if notes.email_saved else calls_voice.confirmed_email(segments)
            if email:
                # The customer confirmed it and the AI never saved it.
                await _in_session(
                    calls_voice.save_confirmed_email,
                    provider_call_id=provider_call_id,
                    email=email,
                )
            if can_hand_off and not call.handed_off and calls_voice.promised_a_person(segments):
                # It told the customer somebody will get in touch but never
                # handed over: without this, nobody would know.
                await _in_session(
                    calls_voice.ai_handoff,
                    provider_call_id=provider_call_id,
                    reason="La IA le dijo al cliente que una persona lo va a contactar.",
                    summary=calls_voice.last_lines(segments),
                )
                wants = calls_voice.wanted(segments)
                if wants:
                    await _in_session(
                        calls_voice.keep_request, provider_call_id=provider_call_id, title=wants
                    )
            log.info(
                "voice.call.over provider_call_id=%s turns=%s passed_on=%s",
                provider_call_id,
                len(segments),
                call.bridge is not None,
            )
            # Passed to a person: the bridge keeps the call and ends it.
            if call.bridge is None:
                await call.stop()

    call.runner_task = asyncio.create_task(run())
    if web:
        call.spawn(connect_limit())
    return call
