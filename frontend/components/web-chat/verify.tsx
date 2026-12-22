import { type FormEvent, useState } from "react";

import type { Locale } from "@/lib/i18n/config";
import type { WebChatText } from "@/lib/i18n/web-chat";
import { ChatError } from "@/lib/web-chat/api";

import { named } from "./thread";
import styles from "./web-chat.module.css";

export type Verification = {
  /** Sends a code to their email. Throws a `ChatError`. */
  request: (email: string, locale: Locale) => Promise<void>;
  /** With the right code the chat becomes the one of that email's owner. */
  confirm: (code: string) => Promise<void>;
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

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const answer = String(new FormData(event.currentTarget).get("answer") ?? "").trim();
    setBusy(true);
    setProblem(null);
    try {
      if (sent) {
        await verification.confirm(answer);
        onDone(true);
        return;
      }
      await verification.request(answer, locale);
      setEmail(answer);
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
        <span className={styles.step}>{sent ? "2/2" : "1/2"}</span>
      </h2>
      <p role="status" className={styles.introHint}>
        {sent ? named(text.codeSent, email) : [why, text.verifyHint].filter(Boolean).join(" ")}
      </p>
      {sent ? (
        <label key="code" className={styles.label}>
          <span>{text.code}</span>
          <input
            name="answer"
            className={`${styles.input} ${styles.codeInput}`}
            autoFocus
            required
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="\s*\d{6}\s*"
            title={text.code}
          />
        </label>
      ) : (
        <label key="email" className={styles.label}>
          <span>{text.email}</span>
          <input
            name="answer"
            className={styles.input}
            autoFocus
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
      <button type="submit" className={styles.start} aria-disabled={busy}>
        {sent ? text.codeConfirm : text.codeSend}
      </button>
      <button
        type="button"
        className={styles.quiet}
        onClick={() => {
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
