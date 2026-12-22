import { Mic, MicOff, PhoneOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { MicrophoneBlocked, type OutgoingAudio, placeCall } from "@/components/calls/call-audio";
import type { WebChatText } from "@/lib/i18n/web-chat";
import { ChatError, type VoiceAnswer } from "@/lib/web-chat/api";
import type { ChatView } from "@/lib/web-chat/chat";

import styles from "./web-chat.module.css";

export type Voice = {
  /** The AI takes the call: its side of the audio. Throws a `ChatError`. */
  start: (sdp: string) => Promise<VoiceAnswer>;
  end: () => void;
};

const CONNECT_MS = 15_000;

function problemOf(error: unknown, text: WebChatText): string {
  if (error instanceof MicrophoneBlocked) return text.micBlocked;
  const { code } = error instanceof ChatError ? error : new ChatError(0);
  if (code === "no_minutes") return text.voiceNoMinutes;
  if (code === "with_a_person") return text.voiceWithPerson;
  return text.voiceBusy;
}

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

/** Talking to the AI, where the writing goes. It starts by being shown and
 *  ends, for whatever reason, by saying `onDone`. */
export function VoiceCall({
  text,
  voice,
  view,
  onDone,
}: {
  text: WebChatText;
  voice: Voice;
  view: ChatView;
  /** With what went wrong, if something did. */
  onDone: (problem: string | null) => void;
}) {
  const speaker = useRef<HTMLAudioElement>(null);
  const audio = useRef<OutgoingAudio | null>(null);
  const [answer, setAnswer] = useState<VoiceAnswer | null>(null);
  const [left, setLeft] = useState<number | null>(null);
  const [muted, setMuted] = useState(false);
  const done = useRef(onDone);
  done.current = onDone;
  const { start, end } = useRef(voice).current;

  useEffect(() => {
    let over = false;
    let asked = false;
    /** The page is gone: nothing here runs again. */
    const leave = () => {
      if (asked) end();
    };
    async function connect() {
      try {
        const line = await placeCall(speaker.current!);
        if (over) return line.close();
        audio.current = line;
        line.onLost(() => done.current(null));
        asked = true;
        const theirs = await start(line.offerSdp);
        if (over) return end(); // They hung up while it was answering.
        await line.applyAnswer(theirs.sdp_answer);
        if (!(await line.waitConnected(CONNECT_MS))) throw new ChatError(0);
        if (over) return;
        line.startSending();
        setAnswer(theirs);
        setLeft(theirs.seconds);
      } catch (error) {
        if (!over) done.current(problemOf(error, text));
      }
    }
    void connect();
    window.addEventListener("pagehide", leave);
    return () => {
      over = true;
      window.removeEventListener("pagehide", leave);
      audio.current?.close();
      audio.current = null;
      leave();
    };
    // Once: showing it is calling.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const counting = left !== null;
  useEffect(() => {
    if (!counting) return;
    const until = Date.now() + (answer?.seconds ?? 0) * 1000;
    const timer = setInterval(() => {
      const now = Math.round((until - Date.now()) / 1000);
      setLeft(Math.max(0, now));
      // The other side hangs up at 0; this is in case it doesn't.
      if (now < -3) done.current(null);
    }, 1000);
    return () => clearInterval(timer);
  }, [counting, answer]);

  // The AI hung up: the thread knows before the audio does.
  const status = view.messages.find((m) => m.id === answer?.message_id)?.call?.status;
  const hungUp = status === "completed" || status === "failed";
  // Closing the window is hanging up: nobody should be heard unawares.
  const closed = !view.open;
  useEffect(() => {
    if (hungUp || closed) done.current(null);
  }, [hungUp, closed]);

  return (
    <div className={styles.call} role="group" aria-label={text.call}>
      {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
      <audio ref={speaker} autoPlay />
      <p role="status" className={styles.callState}>
        {left === null ? text.voiceConnecting : text.voiceOn}
      </p>
      {left === null ? null : (
        <span className={styles.callClock} role="timer" aria-label={text.voiceLeft}>
          {clock(left)}
        </span>
      )}
      <button
        type="button"
        className={styles.attach}
        aria-pressed={muted}
        aria-label={text.mute}
        title={text.mute}
        onClick={() => {
          audio.current?.setMuted(!muted);
          setMuted(!muted);
        }}
      >
        {muted ? <MicOff size={20} aria-hidden /> : <Mic size={20} aria-hidden />}
      </button>
      <button
        type="button"
        className={styles.hangUp}
        aria-label={text.hangUp}
        title={text.hangUp}
        autoFocus
        onClick={() => onDone(null)}
      >
        <PhoneOff size={20} aria-hidden />
      </button>
    </div>
  );
}
