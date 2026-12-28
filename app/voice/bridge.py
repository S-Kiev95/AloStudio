"""A call the voice AI passes to a person, live (F7).

WhatsApp has no "transfer": Meta's audio stays connected to this process.
So when the AI hands over, the process keeps Meta's WebRTC connection,
stops the AI and joins it to the agent's browser with a second WebRTC
connection, relaying the audio both ways:

* :meth:`Bridge.offer` puts the customer on hold (a soft tone every few
  seconds) and returns the offer the agent's browser answers — the same way
  it answers Meta's offer for an ordinary call;
* :meth:`Bridge.answer` takes the browser's answer; once that connection is
  up the two sides hear each other. One that doesn't come up leaves the
  customer on hold, with a new offer for the next agent;
* either side leaving ends it (``on_end``).

Plain aiortc tracks: the connection with Meta is the one Pipecat opened,
reused after its pipeline is gone.
"""

from __future__ import annotations

import asyncio
import contextlib
import fractions
import logging
import os
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

import av
import numpy as np
from aiortc import (
    RTCConfiguration,
    RTCIceServer,
    RTCPeerConnection,
    RTCSessionDescription,
)
from aiortc.mediastreams import MediaStreamError, MediaStreamTrack

log = logging.getLogger(__name__)

# STUN only helps behind NAT; a server with a public IP answers with its own
# address and skips the wait for the STUN reply (5 s on ours, with the
# customer on hold). ``VOICE_STUN_URLS`` (comma separated) turns it on, e.g.
# ``stun:stun.l.google.com:19302``.
ICE_SERVERS = [
    RTCIceServer(urls=url.strip())
    for url in os.environ.get("VOICE_STUN_URLS", "").split(",")
    if url.strip()
]

# How long the browser of the agent who answers has to connect.
CONNECT_SECONDS = 8.0
RATE = 48000
FRAME_SAMPLES = 960  # 20 ms, what Opus carries
TIME_BASE = fractions.Fraction(1, RATE)
# Half a second of audio at most waits to be sent: a slow side drops its
# oldest frames instead of drifting further and further behind.
MAX_BACKLOG_FRAMES = 25
# The hold tone: a soft 425 Hz beep, 0.4 s every 4 s, so the customer knows
# the line is still alive while somebody picks up.
HOLD_EVERY_SECONDS = 4.0
HOLD_BEEP_SECONDS = 0.4
HOLD_HZ = 425
HOLD_LEVEL = 2500


class OutTrack(MediaStreamTrack):
    """Audio we send on one side: what the other side said, paced at
    20 ms frames, with silence — or the hold tone — when there is none."""

    kind = "audio"

    def __init__(self, *, hold: bool) -> None:
        super().__init__()
        self._hold = hold
        self._queue: deque[np.ndarray] = deque(maxlen=MAX_BACKLOG_FRAMES)
        self._resampler = av.AudioResampler(
            format="s16", layout="mono", rate=RATE, frame_size=FRAME_SAMPLES
        )
        self._start: float | None = None
        self._sent = 0

    def feed(self, frame: av.AudioFrame) -> None:
        for out in self._resampler.resample(frame):
            self._queue.append(out.to_ndarray().reshape(-1).copy())

    def stop_hold(self) -> None:
        """The other side is here: no more tone, gaps are silence."""
        self._hold = False
        self._queue.clear()

    async def recv(self) -> av.AudioFrame:
        if self.readyState != "live":
            raise MediaStreamError
        now = time.monotonic()
        if self._start is None:
            self._start = now
        else:
            wait = self._start + self._sent / RATE - now
            if wait > 0:
                await asyncio.sleep(wait)
        samples = self._queue.popleft() if self._queue else self._filler()
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = RATE
        frame.pts = self._sent
        frame.time_base = TIME_BASE
        self._sent += FRAME_SAMPLES
        return frame

    def _filler(self) -> np.ndarray:
        if self._hold and (self._sent / RATE) % HOLD_EVERY_SECONDS < HOLD_BEEP_SECONDS:
            t = (self._sent + np.arange(FRAME_SAMPLES)) / RATE
            return (np.sin(2 * np.pi * HOLD_HZ * t) * HOLD_LEVEL).astype(np.int16)
        return np.zeros(FRAME_SAMPLES, dtype=np.int16)


async def pump(
    source: MediaStreamTrack, sink: Callable[[], OutTrack], forward: Callable[[], bool]
) -> None:
    """Read ``source`` for as long as it lives; pass its audio to ``sink()``
    only while ``forward()``. Reading anyway keeps what was said while
    nobody listened from piling up and arriving late."""
    while True:
        try:
            frame = await source.recv()
        except MediaStreamError:
            return
        if forward():
            sink().feed(frame)


class Bridge:
    """The customer's connection with Meta (``meta_pc``, sending through
    ``replace_track``) joined to an agent's browser."""

    def __init__(
        self,
        *,
        meta_pc: RTCPeerConnection,
        replace_track: Callable[[MediaStreamTrack], None],
        on_end: Callable[[str], Awaitable[None]],
    ) -> None:
        self._meta_pc = meta_pc
        self._replace_track = replace_track
        self._on_end = on_end
        self.to_customer = OutTrack(hold=True)
        self.to_agent = OutTrack(hold=False)
        self.pc: RTCPeerConnection | None = None
        self.live = False
        # An agent took it: their browser is connecting.
        self.answering = False
        # Since when it rings for the agents.
        self.ringing_since = 0.0
        # That browser connected, or it never will.
        self._settled = asyncio.Event()
        self._ended = False
        self._tasks: set[asyncio.Task[Any]] = set()

    def _spawn(self, coro: Awaitable[Any]) -> None:
        task: asyncio.Task[Any] = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def offer(self) -> str:
        """Put the customer on hold and return the offer for the agent."""
        self._replace_track(self.to_customer)
        transceivers = self._meta_pc.getTransceivers()
        if transceivers and transceivers[0].receiver and transceivers[0].receiver.track:
            self._spawn(
                pump(transceivers[0].receiver.track, lambda: self.to_agent, lambda: self.live)
            )

        @self._meta_pc.on("connectionstatechange")
        async def _customer_state() -> None:
            if self._meta_pc.connectionState in ("failed", "closed"):
                await self._end("customer_left")

        return await self._new_offer()

    async def _new_offer(self) -> str:
        """A connection for the next agent: each one takes a single answer,
        and closing it stops the track it was sending."""
        previous = self.pc
        pc = RTCPeerConnection(RTCConfiguration(iceServers=ICE_SERVERS))
        self.pc = pc
        if previous is not None:
            self.to_agent = OutTrack(hold=False)
        self._settled.clear()
        pc.addTrack(self.to_agent)

        @pc.on("track")
        def _agent_track(track: MediaStreamTrack) -> None:
            if track.kind == "audio":
                self._spawn(
                    pump(track, lambda: self.to_customer, lambda: self.live and self.pc is pc)
                )

        @pc.on("connectionstatechange")
        async def _agent_state() -> None:
            if self.pc is not pc:
                return
            if pc.connectionState == "connected" and not self.live:
                self.live = True
                self.to_customer.stop_hold()
                log.info("voice.bridge.live")
                self._settled.set()
            elif pc.connectionState in ("failed", "closed"):
                self._settled.set()
                if self.live:
                    await self._end("agent_left")

        if previous is not None:
            with contextlib.suppress(Exception):
                await previous.close()
        await pc.setLocalDescription(await pc.createOffer())
        self.answering = False
        self.ringing_since = time.monotonic()
        return pc.localDescription.sdp

    async def answer(self, sdp: str) -> str | None:
        """An agent's browser answered the offer. ``None`` once the two sides
        hear each other; if it couldn't connect, the offer for the next one."""
        if self.pc is None:
            raise RuntimeError("no offer yet")
        if self.answering:
            raise RuntimeError("already answered")
        self.answering = True
        try:
            async with asyncio.timeout(CONNECT_SECONDS):
                await self.pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type="answer"))
                await self._settled.wait()
        except Exception as exc:  # noqa: BLE001 — too slow, or an answer that can't be read
            log.info("voice.bridge.not_connected error=%s", type(exc).__name__)
        if self._ended:
            raise RuntimeError("over")
        return None if self.live else await self._new_offer()

    async def _end(self, why: str) -> None:
        if self._ended:
            return
        self._ended = True
        self._settled.set()
        log.info("voice.bridge.over why=%s live=%s", why, self.live)
        await self._on_end(why)

    async def close(self) -> None:
        """Both connections down. Idempotent."""
        self._ended = True
        self._settled.set()
        for task in list(self._tasks):
            task.cancel()
        self.to_customer.stop()
        self.to_agent.stop()
        if self.pc is not None:
            with contextlib.suppress(Exception):
                await self.pc.close()
        with contextlib.suppress(Exception):
            await self._meta_pc.close()


__all__ = ["Bridge", "OutTrack", "pump"]
