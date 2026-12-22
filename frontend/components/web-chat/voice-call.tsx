import { Mic, MicOff, PhoneOff } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { MicrophoneBlocked, type OutgoingAudio, placeCall } from "@/components/calls/call-audio";
import type { WebChatText } from "@/lib/i18n/web-chat";
import { ChatError, type VoiceAnswer } from "@/lib/web-chat/api";
import type { ChatView } from "@/lib/web-chat/chat";

import { PeekRating } from "./peek-rating";
import { type OrbState, SignalOrb } from "./signal-orb";
import styles from "./web-chat.module.css";

export type Voice = {
  /** The AI takes the call: its side of the audio. Throws a `ChatError`. */
  start: (sdp: string) => Promise<VoiceAnswer>;
  end: () => void;
  /** From 1 to 5, how the call of that message went. */
  rate: (message: number, rating: number, comment?: string) => void;
};

const CONNECT_MS = 15_000;

function problemOf(error: unknown, text: WebChatText): string {
  if (error instanceof MicrophoneBlocked) return error.missing ? text.micMissing : text.micBlocked;
  const { code } = error instanceof ChatError ? error : new ChatError(0);
  if (code === "no_minutes") return text.voiceNoMinutes;
  if (code === "with_a_person") return text.voiceWithPerson;
  return text.voiceBusy;
}

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

const LOOK_MS = 80;
/** Louder than this, somebody is speaking. */
const SPEECH = 0.09;
/** A breath between words is not the end of what they say. */
const PAUSE_MS = 700;
/** Longer without an answer, it wasn't thinking: it waits for them. */
const THINK_MS = 8000;

/** What the AI is doing, from what is heard on the line. `level` is for the
 *  orb, which reads it on every frame. */
function useMood(audio: { current: OutgoingAudio | null }, live: boolean) {
  const [mood, setMood] = useState<OrbState>("thinking");
  const level = useRef(0);
  useEffect(() => {
    if (!live) return;
    let answered = 0;
    let said = 0;
    const look = () => {
      const { mine, theirs } = audio.current?.levels() ?? { mine: 0, theirs: 0 };
      const now = Date.now();
      if (theirs > SPEECH) answered = now;
      // Its own voice may come back through the microphone.
      else if (mine > SPEECH && now - answered > PAUSE_MS) said = now;
      const quiet = now - said;
      const next =
        now - answered < PAUSE_MS
          ? "speaking"
          : said > answered && quiet > PAUSE_MS && quiet < THINK_MS
            ? "thinking"
            : "listening";
      level.current = next === "speaking" ? theirs : next === "listening" ? 0.15 + mine : 0;
      setMood(next);
    };
    look();
    const timer = setInterval(look, LOOK_MS);
    return () => clearInterval(timer);
  }, [audio, live]);
  return { mood, level };
}

/** The AI in the middle of the window, where the conversation was. */
function Stage({
  name,
  orb,
  children,
}: {
  name: string;
  orb: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className={styles.stage} role="group" aria-label={name}>
      {orb}
      {children}
    </div>
  );
}

const ORB = 208;

/** Before the call: the browser is about to ask for the microphone, and who
 *  isn't told refuses it. Here too when it is refused, with how to allow it. */
export function VoiceReady({
  text,
  color,
  minutes,
  problem,
  onStart,
  onBack,
}: {
  text: WebChatText;
  color: string;
  minutes: number;
  problem: string | null;
  onStart: () => void;
  onBack: () => void;
}) {
  return (
    <Stage name={text.talk} orb={<SignalOrb state="idle" color={color} size={ORB} />}>
      <h2 className={styles.stageTitle}>{text.talk}</h2>
      {problem ? (
        <p role="alert" className={styles.problem}>
          {problem}
        </p>
      ) : (
        <p className={styles.introHint}>
          {text.voiceFor.replace("{minutes}", String(minutes))} {text.voiceReady}
        </p>
      )}
      <button type="button" className={styles.start} autoFocus onClick={onStart}>
        <Mic size={18} aria-hidden />
        {problem ? text.retry : text.voiceStart}
      </button>
      <button type="button" className={styles.quiet} onClick={onBack}>
        {text.back}
      </button>
    </Stage>
  );
}

/** After the call: how it went. Kept as soon as they choose a star, since
 *  many leave right after; the comment is for whoever has something to add. */
export function VoiceRating({
  text,
  onRate,
  onDone,
}: {
  text: WebChatText;
  onRate: (rating: number, comment?: string) => void;
  onDone: () => void;
}) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const title = useRef<HTMLHeadingElement>(null);
  const rate = useRef(onRate);
  rate.current = onRate;

  // The call's buttons are gone, and the focus with them.
  useEffect(() => title.current?.focus(), []);

  useEffect(() => {
    if (!rating) return;
    // With the arrows they go through several before the one they want.
    const timer = setTimeout(() => rate.current(rating), 500);
    return () => clearTimeout(timer);
  }, [rating]);

  const names = [text.rate1, text.rate2, text.rate3, text.rate4, text.rate5];
  return (
    <div className={styles.stage} role="group" aria-label={text.rateTitle}>
      <h2 ref={title} tabIndex={-1} className={styles.stageTitle}>
        {rating ? text.rateThanks : text.rateTitle}
      </h2>
      <PeekRating value={rating} labels={names} label={text.rateTitle} onChange={setRating} />
      <p className={styles.introHint}>{rating ? names[rating - 1] : text.rateHint}</p>
      {rating ? (
        <>
          <textarea
            className={styles.comment}
            rows={3}
            maxLength={1000}
            aria-label={text.rateComment}
            placeholder={text.rateComment}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
          <button
            type="button"
            className={styles.start}
            onClick={() => {
              onRate(rating, comment.trim() || undefined);
              onDone();
            }}
          >
            {comment.trim() ? text.send : text.rateDone}
          </button>
        </>
      ) : (
        <button type="button" className={styles.quiet} onClick={onDone}>
          {text.rateSkip}
        </button>
      )}
    </div>
  );
}

/** Talking to the AI, where the writing goes. It starts by being shown and
 *  ends, for whatever reason, by saying `onDone`. */
export function VoiceCall({
  text,
  color,
  voice,
  view,
  onDone,
}: {
  text: WebChatText;
  color: string;
  voice: Voice;
  view: ChatView;
  /** With what went wrong, if something did, and whether calling again may
   *  do: the microphone, once allowed, or a call that was cut off. `over`
   *  is the message of a call that they had and ended well. */
  onDone: (problem: string | null, again?: boolean, over?: number) => void;
}) {
  const speaker = useRef<HTMLAudioElement>(null);
  const audio = useRef<OutgoingAudio | null>(null);
  const [answer, setAnswer] = useState<VoiceAnswer | null>(null);
  const [left, setLeft] = useState<number | null>(null);
  const [muted, setMuted] = useState(false);
  const done = useRef(onDone);
  done.current = onDone;
  /** The call's message, once the AI said something: before, there is
   *  nothing to ask them about. */
  const heard = useRef<number | undefined>(undefined);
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
        line.onLost(() => done.current(null, false, heard.current));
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
        if (!over) done.current(problemOf(error, text), error instanceof MicrophoneBlocked);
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
      if (now < -3) done.current(null, false, heard.current);
    }, 1000);
    return () => clearInterval(timer);
  }, [counting, answer]);

  const { mood, level } = useMood(audio, counting);
  if (counting && mood === "speaking") heard.current = answer?.message_id;

  // The AI hung up: the thread knows before the audio does.
  const status = view.messages.find((m) => m.id === answer?.message_id)?.call?.status;
  const hungUp = status === "completed";
  const cut = status === "failed";
  // Closing the window is hanging up: nobody should be heard unawares.
  const closed = !view.open;
  useEffect(() => {
    if (closed) done.current(null);
    else if (hungUp) done.current(null, false, heard.current);
    else if (cut) done.current(text.voiceCut, true);
  }, [hungUp, closed, cut, text]);

  return (
    <Stage
      name={text.call}
      orb={
        <SignalOrb
          state={counting ? mood : "thinking"}
          level={counting ? level : undefined}
          color={color}
          size={ORB}
        />
      }
    >
      {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
      <audio ref={speaker} autoPlay />
      {counting ? (
        <>
          {/* It changes with every sentence: not for a screen reader, which
              would speak over the call. */}
          <p className={styles.stageTitle} aria-hidden>
            {mood === "speaking" ? text.speaking : mood === "thinking" ? text.thinking : text.listening}
          </p>
          <p className={styles.callClock}>
            <span role="status">{text.voiceOn}</span>
            <span role="timer" aria-label={text.voiceLeft} title={text.voiceLeft}>
              {clock(left)}
            </span>
          </p>
        </>
      ) : (
        <p role="status" className={styles.stageTitle}>
          {text.voiceConnecting}
        </p>
      )}
      <div className={styles.callButtons}>
        <button
          type="button"
          className={styles.muteCall}
          aria-pressed={muted}
          aria-label={text.mute}
          title={text.mute}
          onClick={() => {
            audio.current?.setMuted(!muted);
            setMuted(!muted);
          }}
        >
          {muted ? <MicOff size={24} aria-hidden /> : <Mic size={24} aria-hidden />}
        </button>
        <button
          type="button"
          className={styles.hangUp}
          aria-label={text.hangUp}
          title={text.hangUp}
          autoFocus
          onClick={() => onDone(null, false, heard.current)}
        >
          <PhoneOff size={24} aria-hidden />
        </button>
      </div>
    </Stage>
  );
}
