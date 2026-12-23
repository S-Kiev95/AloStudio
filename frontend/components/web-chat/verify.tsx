import { type FormEvent, useEffect, useRef, useState } from "react";

import type { Locale } from "@/lib/i18n/config";
import type { WebChatText } from "@/lib/i18n/web-chat";
import { ChatError } from "@/lib/web-chat/api";

import {
  ACCEPT_MS,
  CODE_LENGTH,
  CodeSlots,
  type CodeState,
  REJECT_MS,
} from "./code-slots";
import { GoogleButton } from "./google-button";
import { named } from "./thread";
import styles from "./web-chat.module.css";

export type Verification = {
  /** Sends a code to their email. Throws a `ChatError`. */
  request: (email: string, locale: Locale) => Promise<void>;
  /** With the right code the chat becomes the one of that email's owner. */
  confirm: (code: string) => Promise<void>;
  /** With their Google account; false if they closed its window. */
  google?: () => Promise<boolean>;
  /** Forgets them in this browser. */
  leave: () => void;
};

function problemOf(error: unknown, text: WebChatText): string {
  const { status, code } = error instanceof ChatError ? error : new ChatError(0);
  if (code === "wrong_code") return text.codeWrong;
  if (code === "invalid_email") return text.emailHint;
  if (status === 429) return text.codeTooMany;
  if (status === 403) return text.notAllowed;
  return text.codeFailed;
}

/** Their email first, and then the code that reached it. */
export function Verify({
  text,
  locale,
  why,
  told,
  verification,
  onDone,
}: {
  text: WebChatText;
  locale: Locale;
  /** What it is needed for, if they didn't come for it. */
  why: string | null;
  /** The address they already gave, if any. */
  told: string;
  verification: Verification;
  onDone: (verified: boolean) => void;
}) {
  const [email, setEmail] = useState(told);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [state, setState] = useState<CodeState>("idle");
  const { google } = verification;
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  /** On its own with the last number: there is nothing else to decide. */
  async function confirm(answer: string) {
    if (busy || answer.length < CODE_LENGTH) return;
    setBusy(true);
    setProblem(null);
    try {
      await verification.confirm(answer);
      setState("success");
      timer.current = setTimeout(() => onDone(true), ACCEPT_MS);
    } catch (error) {
      setProblem(problemOf(error, text));
      setState("error");
      timer.current = setTimeout(() => {
        setCode("");
        setState("idle");
        setBusy(false);
      }, REJECT_MS);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sent) return confirm(code);
    if (busy) return;
    const answer = String(new FormData(event.currentTarget).get("answer") ?? "").trim();
    setBusy(true);
    setProblem(null);
    try {
      await verification.request(answer, locale);
      setEmail(answer);
      setCode("");
      setSent(true);
    } catch (error) {
      setProblem(problemOf(error, text));
    }
    setBusy(false);
  }

  return (
    <form className={styles.intro} onSubmit={submit}>
      <h2 className={styles.introTitle}>
        {text.verify}
        {google && !sent ? null : <span className={styles.step}>{sent ? "2/2" : "1/2"}</span>}
      </h2>
      <p role="status" className={styles.introHint}>
        {sent
          ? named(text.codeSent, email)
          : google
            ? (why ?? text.googleFor)
            : [why, text.verifyHint].filter(Boolean).join(" ")}
      </p>
      {google && !sent ? (
        <>
          <GoogleButton text={text} verify={google} onDone={() => onDone(true)} />
          <p className={styles.or}>{text.orCode}</p>
        </>
      ) : null}
      {sent ? (
        <CodeSlots
          value={code}
          state={state}
          label={text.code}
          onChange={(next) => {
            setCode(next);
            if (next) setProblem(null);
            void confirm(next);
          }}
        />
      ) : (
        <label key="email" className={styles.label}>
          <span>{text.email}</span>
          <input
            name="answer"
            className={styles.input}
            // Google is the short way: the keyboard would cover it.
            autoFocus={!google}
            required
            type="email"
            autoComplete="email"
            defaultValue={email}
            maxLength={100}
            pattern="[^@\s]+@[^@\s]+\.[^@\s]+"
            title={text.emailHint}
          />
        </label>
      )}
      {problem ? (
        <p role="alert" className={styles.problem}>
          {problem}
        </p>
      ) : null}
      <button
        type="submit"
        className={google && !sent ? styles.second : styles.start}
        aria-disabled={busy || (sent && code.length < CODE_LENGTH)}
      >
        {sent ? text.codeConfirm : text.codeSend}
      </button>
      <button
        type="button"
        className={styles.quiet}
        onClick={() => {
          if (sent && busy) return;
          setProblem(null);
          if (sent) setSent(false);
          else onDone(false);
        }}
      >
        {sent ? text.codeAgain : text.back}
      </button>
    </form>
  );
}
