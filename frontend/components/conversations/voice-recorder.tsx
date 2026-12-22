"use client";

import { ChevronLeft, Mic } from "lucide-react";
import { type CSSProperties, type PointerEvent, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

import styles from "./voice-recorder.module.css";

/** It stops by itself here, and what was said is kept. A longer one goes over
 *  the 512 KB that WhatsApp plays without downloading. */
const MAX_SECONDS = 4 * 60;
/** Less than this was a slip of the finger. */
const MIN_MS = 700;
/** Held longer than this, letting go stops it; a tap leaves it recording. */
const HOLD_MS = 300;
const CANCEL_PX = 64;
const SAMPLE_MS = 1000 / 15;
const BARS = 80;

export type Recording = { blob: Blob; seconds: number };

type Take = {
  recorder: MediaRecorder;
  audio: AudioContext | null;
  startedAt: number;
  keep: boolean;
};

export function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

/** The last seconds of sound, the newest at the right. */
function draw(canvas: HTMLCanvasElement, bars: number[]) {
  const pen = canvas.getContext("2d");
  if (!pen) return;
  const scale = Math.min(2, window.devicePixelRatio || 1);
  const width = Math.round(canvas.clientWidth * scale);
  const height = Math.round(canvas.clientHeight * scale);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  pen.clearRect(0, 0, width, height);
  pen.fillStyle = getComputedStyle(canvas).color;
  const bar = 2 * scale;
  const step = 3 * scale;
  for (let i = 0; i < bars.length; i += 1) {
    const x = width - (i + 1) * step;
    if (x < 0) break;
    const level = bars[bars.length - 1 - i];
    const h = Math.max(bar, (0.1 + 0.9 * level) * height);
    pen.globalAlpha = (0.4 + 0.6 * level) * Math.min(1, x / (width * 0.4));
    pen.fillRect(x, (height - h) / 2, bar, h);
  }
}

/**
 * The microphone of the inbox (React Bits' VoicePill, with our icons and a
 * real recording behind). A tap records until the next one; held, it stops
 * on letting go, and sliding left throws it away, as in WhatsApp. It records
 * only once the browser gives the microphone, and nothing is sent from here.
 */
export function VoiceRecorder({
  labels,
  disabled = false,
  onRecorded,
  onStart,
  onBlocked,
}: {
  labels: { record: string; stop: string; cancel: string };
  disabled?: boolean;
  onRecorded: (recording: Recording) => void;
  onStart?: () => void;
  /** The browser gave no microphone. */
  onBlocked: () => void;
}) {
  const [state, setState] = useState<"idle" | "asking" | "recording">("idle");
  const root = useRef<HTMLButtonElement>(null);
  const wave = useRef<HTMLCanvasElement>(null);
  const time = useRef<HTMLSpanElement>(null);
  const take = useRef<Take | null>(null);
  const press = useRef<{ id: number; x: number; own: boolean } | null>(null);
  const gone = useRef(false);
  const told = useRef(onRecorded);
  told.current = onRecorded;

  function stop(keep: boolean) {
    const now = take.current;
    if (!now || now.recorder.state === "inactive") return;
    now.keep = keep;
    now.recorder.stop();
  }

  async function start() {
    onStart?.();
    setState("asking");
    let stream: MediaStream;
    let recorder: MediaRecorder;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      if (gone.current) return;
      setState("idle");
      onBlocked();
      return;
    }
    const letGo = () => stream.getTracks().forEach((track) => track.stop());
    if (gone.current) return letGo();
    try {
      recorder = new MediaRecorder(stream);
    } catch {
      letGo();
      setState("idle");
      onBlocked();
      return;
    }
    const chunks: Blob[] = [];
    const now: Take = { recorder, audio: null, startedAt: performance.now(), keep: true };
    recorder.ondataavailable = (event) => chunks.push(event.data);
    recorder.onstop = () => {
      const ms = performance.now() - now.startedAt;
      letGo();
      void now.audio?.close();
      take.current = null;
      if (gone.current) return;
      slide(0);
      setState("idle");
      if (now.keep && ms >= MIN_MS) {
        told.current({
          blob: new Blob(chunks, { type: recorder.mimeType || "audio/webm" }),
          seconds: Math.max(1, Math.round(ms / 1000)),
        });
      }
    };
    take.current = now;
    recorder.start();
    setState("recording");
  }

  // Its clock and its wave.
  useEffect(() => {
    const now = take.current;
    if (state !== "recording" || !now) return;
    const bars: number[] = Array(BARS).fill(0);
    let analyser: AnalyserNode | null = null;
    try {
      now.audio = new AudioContext();
      // Born asleep if the browser took a while to ask.
      void now.audio.resume();
      analyser = now.audio.createAnalyser();
      analyser.fftSize = 1024;
      now.audio.createMediaStreamSource(now.recorder.stream).connect(analyser);
    } catch {
      // It records all the same, without the wave.
    }
    const samples = new Float32Array(analyser?.fftSize ?? 0);
    const id = window.setInterval(() => {
      const seconds = (performance.now() - now.startedAt) / 1000;
      if (time.current) time.current.textContent = clock(seconds);
      if (seconds >= MAX_SECONDS) stop(true);
      if (!analyser || !wave.current) return;
      analyser.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const sample of samples) sum += sample * sample;
      bars.push(Math.min(1, Math.sqrt(sum / samples.length) * 6));
      bars.shift();
      draw(wave.current, bars);
    }, SAMPLE_MS);
    return () => window.clearInterval(id);
  }, [state]);

  // Leaving the conversation lets go of the microphone, and drops it.
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      stop(false);
    };
  }, []);

  function slide(px: number) {
    root.current?.style.setProperty("--slide", `${-px}px`);
    root.current?.style.setProperty("--cancel", String(Math.min(1, px / CANCEL_PX)));
  }

  function toggle() {
    if (state === "recording") stop(true);
    else if (state === "idle") void start();
  }

  function onPointerDown(event: PointerEvent<HTMLButtonElement>) {
    if (event.button !== 0 || !event.isPrimary || press.current) return;
    press.current = { id: event.pointerId, x: event.clientX, own: state === "idle" };
    event.currentTarget.setPointerCapture?.(event.pointerId);
    if (state === "idle") void start();
  }

  function onPointerMove(event: PointerEvent<HTMLButtonElement>) {
    const held = press.current;
    if (!held?.own || held.id !== event.pointerId || state !== "recording") return;
    const px = Math.max(0, held.x - event.clientX);
    root.current?.toggleAttribute("data-sliding", px > 4);
    slide(Math.min(CANCEL_PX, px));
    if (px >= CANCEL_PX) {
      endPress();
      stop(false);
    }
  }

  function endPress() {
    press.current = null;
    root.current?.removeAttribute("data-sliding");
    slide(0);
  }

  function onPointerUp(event: PointerEvent<HTMLButtonElement>) {
    const held = press.current;
    if (!held || held.id !== event.pointerId) return;
    endPress();
    const now = take.current;
    // Not recording yet (the browser is asking): it goes on as a tap.
    if (!now) return;
    if (!held.own || performance.now() - now.startedAt >= HOLD_MS) stop(true);
  }

  const recording = state === "recording";
  return (
    <button
      ref={root}
      type="button"
      disabled={disabled}
      aria-label={recording ? labels.stop : labels.record}
      title={recording ? labels.stop : labels.record}
      aria-pressed={recording}
      aria-busy={state === "asking" || undefined}
      className={cn(styles.pill, "focus-visible:outline-none")}
      data-state={state}
      style={{ "--slide": "0px", "--cancel": 0 } as CSSProperties}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      // The system took the finger: it keeps recording rather than lose it.
      onPointerCancel={endPress}
      onKeyDown={(event) => {
        if (event.key === "Escape" && recording) {
          event.stopPropagation();
          stop(false);
        }
      }}
      // With the mouse or a finger, the press already did it.
      onClick={(event) => {
        if (event.detail === 0) toggle();
      }}
      onContextMenu={(event) => event.preventDefault()}
    >
      <span className={styles.capsule} aria-hidden />
      <canvas ref={wave} className={styles.wave} aria-hidden />
      <span className={styles.cancel} aria-hidden>
        <ChevronLeft size={13} strokeWidth={2.2} />
        {labels.cancel}
      </span>
      <span ref={time} className={styles.time} aria-hidden>
        0:00
      </span>
      <span className={styles.glyph}>
        <Mic className={styles.mic} size={16} aria-hidden />
        <span className={styles.stop} aria-hidden />
      </span>
    </button>
  );
}
