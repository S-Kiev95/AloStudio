"""The live hand-over's audio bridge (F7), with real WebRTC on this machine.

Three peers: "Meta" (the customer, a 300 Hz tone), our side of Meta's call
(what Pipecat opened in the voice process) and the agent's browser (a
700 Hz tone). The bridge must put the customer on hold, then let each one
hear the other, and end when one side leaves.
"""

from __future__ import annotations

import asyncio
import contextlib
import fractions
import time
from collections.abc import AsyncIterator

import pytest

pytest.importorskip("aiortc")

import numpy as np
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamTrack

from app.voice import bridge as bridge_module
from app.voice.bridge import HOLD_HZ, Bridge, OutTrack

pytestmark = pytest.mark.unit

RATE = 48000


class Tone(MediaStreamTrack):
    kind = "audio"

    def __init__(self, hz: float) -> None:
        super().__init__()
        self.hz = hz
        self.sent = 0
        self.start: float | None = None

    async def recv(self):
        import av

        if self.start is None:
            self.start = time.monotonic()
        else:
            wait = self.start + self.sent / RATE - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
        t = (self.sent + np.arange(960)) / RATE
        samples = (np.sin(2 * np.pi * self.hz * t) * 8000).astype(np.int16)
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = RATE
        frame.pts = self.sent
        frame.time_base = fractions.Fraction(1, RATE)
        self.sent += 960
        return frame


def _mono(frame) -> np.ndarray:
    data = frame.to_ndarray().reshape(-1).astype(np.float64)
    channels = len(frame.layout.channels)
    return data.reshape(-1, channels).mean(axis=1) if channels > 1 else data


async def _hear(track: MediaStreamTrack, seconds: float) -> np.ndarray:
    chunks: list[np.ndarray] = []
    rate = RATE
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        frame = await asyncio.wait_for(track.recv(), timeout=5)
        rate = frame.sample_rate
        chunks.append(_mono(frame))
    audio = np.concatenate(chunks)
    return audio if rate == RATE else np.interp(
        np.arange(0, len(audio), rate / RATE), np.arange(len(audio)), audio
    )


def _loudest_hz(audio: np.ndarray) -> float:
    spectrum = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
    freqs = np.fft.rfftfreq(len(audio), 1 / RATE)
    return float(freqs[int(np.argmax(spectrum[1:])) + 1])


def _peer() -> RTCPeerConnection:
    """Both ends are on this machine: without the 5 s that Google's STUN can
    take, while the audio nobody reads piles up."""
    return RTCPeerConnection(RTCConfiguration(iceServers=[]))


async def _connected(pc: RTCPeerConnection) -> None:
    for _ in range(200):
        if pc.connectionState == "connected":
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"never connected: {pc.connectionState}")


@contextlib.asynccontextmanager
async def _passing_on() -> AsyncIterator[tuple[Bridge, dict[str, MediaStreamTrack], list[str]]]:
    """A customer on the line whose call is being passed on: the bridge, what
    each one hears, and why it ended."""
    received: dict[str, MediaStreamTrack] = {}

    # Meta's side, with the customer talking.
    meta = _peer()
    meta.addTrack(Tone(300))

    @meta.on("track")
    def _meta_hears(track):
        received["customer_hears"] = track

    # Our side of Meta's call, as the voice process has it.
    ours = _peer()
    ours.addTrack(OutTrack(hold=False))
    await meta.setLocalDescription(await meta.createOffer())
    await ours.setRemoteDescription(meta.localDescription)
    await ours.setLocalDescription(await ours.createAnswer())
    await meta.setRemoteDescription(ours.localDescription)
    await _connected(ours)

    ended: list[str] = []

    async def _on_end(why: str) -> None:
        ended.append(why)

    bridge = Bridge(
        meta_pc=ours,
        replace_track=lambda track: ours.getTransceivers()[0].sender.replaceTrack(track),
        on_end=_on_end,
    )
    try:
        yield bridge, received, ended
    finally:
        await bridge.close()
        await meta.close()
        await ours.close()


async def _browser(offer: str, received: dict[str, MediaStreamTrack]) -> RTCPeerConnection:
    """An agent's browser, with its answer to the offer ready."""
    agent = _peer()

    @agent.on("track")
    def _agent_hears(track):
        received["agent_hears"] = track

    await agent.setRemoteDescription(RTCSessionDescription(sdp=offer, type="offer"))
    agent.addTrack(Tone(700))
    await agent.setLocalDescription(await agent.createAnswer())
    return agent


async def _both_hear_each_other(received: dict[str, MediaStreamTrack]) -> None:
    await asyncio.sleep(0.5)  # let the audio settle on both legs
    customer_hears = await _hear(received["customer_hears"], 1.0)
    agent_hears = await _hear(received["agent_hears"], 1.0)
    assert abs(_loudest_hz(customer_hears) - 700) < 15
    assert abs(_loudest_hz(agent_hears) - 300) < 15


async def test_the_customer_waits_on_hold_then_both_hear_each_other():
    async with _passing_on() as (bridge, received, ended):
        offer = await bridge.offer()
        assert "m=audio" in offer

        # On hold: the customer hears the beep, nobody else yet.
        hold = await _hear(received["customer_hears"], 1.0)
        assert abs(_loudest_hz(hold) - HOLD_HZ) < 15

        # The agent's browser answers the bridge's offer.
        agent = await _browser(offer, received)
        assert await bridge.answer(agent.localDescription.sdp) is None
        assert bridge.live
        await _both_hear_each_other(received)

        # The agent hangs up: the bridge says so once.
        await agent.close()
        for _ in range(100):
            if ended:
                break
            await asyncio.sleep(0.05)
        assert ended == ["agent_left"]


async def test_whoever_cannot_connect_leaves_the_call_for_the_next(monkeypatch):
    monkeypatch.setattr(bridge_module, "CONNECT_SECONDS", 1.0)
    async with _passing_on() as (bridge, received, ended):
        first = await bridge.offer()
        second = await bridge.answer("this is not an answer")
        assert second is not None and second != first

        # A browser on a network that lets nothing through.
        blocked = await _browser(second, received)
        await blocked.close()
        third = await bridge.answer(blocked.localDescription.sdp)
        assert third is not None and third != second
        assert not bridge.live and not bridge.answering and ended == []
        hold = await _hear(received["customer_hears"], 1.0)
        assert abs(_loudest_hz(hold) - HOLD_HZ) < 15

        agent = await _browser(third, received)
        assert await bridge.answer(agent.localDescription.sdp) is None
        await _both_hear_each_other(received)
        await agent.close()


async def test_a_customer_who_leaves_while_the_agent_connects_ends_it(monkeypatch):
    async with _passing_on() as (bridge, received, ended):
        blocked = await _browser(await bridge.offer(), received)
        await blocked.close()
        answering = asyncio.create_task(bridge.answer(blocked.localDescription.sdp))
        await asyncio.sleep(0.2)
        started = time.monotonic()
        await bridge._meta_pc.close()
        with pytest.raises(RuntimeError):
            await answering
        # Without waiting for the browser that isn't coming.
        assert time.monotonic() - started < 2
        assert ended == ["customer_left"]


async def test_out_track_paces_frames_and_falls_back_to_silence():
    track = OutTrack(hold=False)
    start = time.monotonic()
    frames = [await track.recv() for _ in range(10)]
    elapsed = time.monotonic() - start
    assert [f.samples for f in frames] == [960] * 10
    assert [f.pts for f in frames] == [960 * i for i in range(10)]
    # 10 frames of 20 ms: the first goes at once, the other nine on the clock.
    assert 0.15 < elapsed < 0.6
    assert not np.any(frames[-1].to_ndarray())
    track.stop()
