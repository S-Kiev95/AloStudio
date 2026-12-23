import { ArrowUp, BadgeCheck, ChevronRight, FileText, MailCheck, Mic, Paperclip, X } from "lucide-react";
import {
  type CSSProperties,
  type FormEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import type { Locale } from "@/lib/i18n/config";
import type { WebChatText } from "@/lib/i18n/web-chat";
import type { VisitorDetails } from "@/lib/web-chat/api";
import { type ChatView, isOwn } from "@/lib/web-chat/chat";
import { type ChatField, type ChatSettings, inkOn } from "@/lib/web-chat/settings";

import { GoogleButton } from "./google-button";
import { SignalOrb } from "./signal-orb";
import { named, Thread } from "./thread";
import { type Verification, Verify } from "./verify";
import { type Voice, VoiceCall, VoiceRating, VoiceReady } from "./voice-call";
import styles from "./web-chat.module.css";

export type ChatActions = {
  send: (content: string, files: File[]) => void;
  introduce: (answers: VisitorDetails) => void;
  retry: (key: string) => void;
  discard: (key: string) => void;
  older: () => Promise<void>;
  end: () => Promise<void>;
  /** Not in the panel's preview. */
  verification?: Verification;
  /** Not in the panel's preview either. */
  voice?: Voice;
  /** Only with a site around it. */
  close?: () => void;
};

/** What the window looks like, with whatever conversation it is given: the
 *  visitor's (`VisitorChat`) or the panel's preview. */
export function ChatWindow({
  settings,
  text,
  locale,
  view,
  actions,
}: {
  settings: ChatSettings;
  text: WebChatText;
  locale: Locale;
  view: ChatView;
  actions: ChatActions;
}) {
  const [introduced, setIntroduced] = useState(false);
  /** What they said their email is, to verify it without typing it again. */
  const [email, setEmail] = useState("");
  /** For what, if they are verifying their email. */
  const [verifying, setVerifying] = useState<"chat" | "voice" | null>(null);
  /** A number: the message of the call that has just ended, to rate it. */
  const [talking, setTalking] = useState<"ready" | "call" | number | null>(null);
  /** Why the call can't be, or stopped. */
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const { verification, voice } = actions;
  const blank = view.messages.length + view.pending.length === 0;
  // Google gives the name and the email: asking whoever may leave them empty
  // would only be in the way.
  const spared =
    verification?.google && settings.fields.every((f) => !f.required && f.name !== "phone_number");
  const asking =
    settings.fields.length > 0 && view.visitor === "new" && !introduced && blank && !spared;
  // Until the team takes it: the AI hands it over (open), or a person answers.
  const answers = view.messages.filter((message) => !isOwn(message));
  const ai =
    settings.ai &&
    view.status !== "open" &&
    view.status !== "snoozed" &&
    answers[answers.length - 1]?.sender?.type !== "agent";
  // While it loads, whether they are verified isn't known yet.
  const known = view.visitor !== "unknown" && !view.loading;
  const verify = (why: "chat" | "voice") => {
    setVoiceNote(null);
    setVerifying(why);
  };
  const onVerify =
    verification && known && !view.verified && !verifying && !talking
      ? () => verify("chat")
      : undefined;
  const minutes = Math.round(settings.voice_seconds / 60);
  const onTalk =
    voice && verification && ai && minutes > 0 && known && !verifying && !talking
      ? () => {
          setVoiceNote(null);
          if (view.verified) setTalking("ready");
          else setVerifying("voice");
        }
      : undefined;
  // Whoever has just arrived is told what they can do here; afterwards the
  // same is by the writing.
  const google = onVerify && verification?.google;
  const choosing = blank && Boolean(onTalk || onVerify);
  // A phone isn't something Google knows: the form asks for it.
  const googleInForm =
    asking && google && !settings.fields.some((f) => f.required && f.name === "phone_number");

  return (
    <section
      aria-label={settings.title}
      className={styles.window}
      data-theme={settings.theme}
      style={{ "--accent": settings.color, "--ink": inkOn(settings.color) } as CSSProperties}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !event.nativeEvent.isComposing) actions.close?.();
      }}
    >
      <header className={styles.header}>
        <span className={styles.mark} data-ai={ai || undefined} aria-hidden>
          {ai ? null : [...settings.title.trim()][0]}
        </span>
        <div className={styles.heading}>
          <h1 className={styles.title}>{settings.title}</h1>
          {settings.tagline ? <p className={styles.tagline}>{settings.tagline}</p> : null}
        </div>
        {actions.close ? (
          <button
            type="button"
            className={styles.close}
            aria-label={text.close}
            onClick={actions.close}
          >
            <X size={22} aria-hidden />
          </button>
        ) : null}
      </header>

      {talking && voice ? null : (
        <Thread
          settings={settings}
          text={text}
          locale={locale}
          view={view}
          actions={actions}
          welcome={
            blank ? (
              <div className={styles.welcome}>
                {ai && !asking ? (
                  <SignalOrb state="idle" color={settings.color} size={104} paused={!view.open} />
                ) : null}
                <p className={styles.greeting}>{settings.greeting || text.greeting}</p>
                {choosing ? (
                  <div className={styles.choices}>
                    {onTalk ? (
                      <Choice
                        icon={<Mic size={20} />}
                        name={text.talk}
                        hint={
                          text.voiceFor.replace("{minutes}", String(minutes)) +
                          (view.verified ? "" : ` ${text.voiceFirst}`)
                        }
                        onClick={onTalk}
                      />
                    ) : null}
                    {onVerify && !google ? (
                      <Choice
                        icon={<MailCheck size={20} />}
                        name={text.verify}
                        hint={text.verifyFor}
                        onClick={onVerify}
                      />
                    ) : null}
                    {google && !asking ? (
                      <>
                        <GoogleButton text={text} verify={google} />
                        <p className={styles.googleFor}>{text.googleFor}</p>
                      </>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : null
          }
        />
      )}

      {view.visitor === "unknown" ? null : verifying && verification ? (
        <Verify
          text={text}
          locale={locale}
          why={verifying === "voice" ? text.voiceVerify : null}
          told={email}
          verification={verification}
          onDone={(verified) => {
            setVerifying(null);
            if (!verified) return;
            setIntroduced(true);
            // On to what they came for.
            if (verifying === "voice") setTalking("ready");
          }}
        />
      ) : talking === "ready" ? (
        <VoiceReady
          text={text}
          color={settings.color}
          minutes={minutes}
          problem={voiceNote}
          onStart={() => {
            setVoiceNote(null);
            setTalking("call");
          }}
          onBack={() => {
            setVoiceNote(null);
            setTalking(null);
          }}
        />
      ) : typeof talking === "number" ? (
        <VoiceRating
          text={text}
          onRate={(rating, comment) => voice?.rate(talking, rating, comment)}
          onDone={() => setTalking(null)}
        />
      ) : asking ? (
        <Intro
          fields={settings.fields}
          text={text}
          open={view.open}
          google={googleInForm ? google : undefined}
          onDone={(answers) => {
            actions.introduce(answers);
            setEmail(answers.email ?? "");
            setIntroduced(true);
          }}
        />
      ) : talking && voice ? (
        <VoiceCall
          text={text}
          color={settings.color}
          voice={voice}
          view={view}
          onDone={(problem, again, over) => {
            setTalking(again ? "ready" : (over ?? null));
            setVoiceNote(problem);
          }}
        />
      ) : (
        <Composer
          attachments={settings.attachments}
          note={voiceNote}
          onTalk={choosing ? undefined : onTalk}
          text={text}
          open={view.open}
          // Straight from the form: what comes next is writing.
          autoFocus={introduced}
          onSend={(content, files) => {
            setVoiceNote(null);
            actions.send(content, files);
          }}
        />
      )}

      <Footer
        ai={ai}
        text={text}
        // Nothing to leave or end while they talk: that is hanging up.
        verified={view.verified && !talking}
        // With Google above, the code is the other way in.
        onVerify={choosing && (!google || asking) ? undefined : onVerify}
        onLeave={
          verification &&
          (() => {
            setTalking(null);
            verification.leave();
            setIntroduced(false);
          })
        }
        onEnd={
          !talking && settings.end_conversation && view.status && view.status !== "resolved"
            ? actions.end
            : undefined
        }
      />
    </section>
  );
}

function Choice({
  icon,
  name,
  hint,
  onClick,
}: {
  icon: ReactNode;
  name: string;
  hint: string;
  onClick: () => void;
}) {
  const id = useId();
  return (
    <button
      type="button"
      className={styles.option}
      aria-labelledby={id}
      aria-describedby={`${id}-hint`}
      onClick={onClick}
    >
      <span className={styles.optionIcon} aria-hidden>
        {icon}
      </span>
      <span className={styles.optionText}>
        <strong id={id}>{name}</strong>
        <span id={`${id}-hint`}>{hint}</span>
      </span>
      <ChevronRight size={18} aria-hidden />
    </button>
  );
}

/** The cursor ready when the window opens. Not on a phone, where the
 *  keyboard would cover half of it before they have read anything. */
function useFocusOnOpen(ref: RefObject<HTMLElement | null>, open: boolean) {
  useEffect(() => {
    if (open && window.matchMedia("(pointer: fine)").matches) ref.current?.focus();
  }, [ref, open]);
}

// --- Before the chat ---------------------------------------------------------
const INPUTS: Record<
  ChatField["name"],
  {
    label: "name" | "email" | "phone";
    hint?: "emailHint" | "phoneHint";
    type: string;
    autoComplete: string;
    pattern: string;
  }
> = {
  // Spaces alone are not a name.
  name: { label: "name", type: "text", autoComplete: "name", pattern: ".*\\S.*" },
  email: {
    label: "email",
    hint: "emailHint",
    type: "email",
    autoComplete: "email",
    pattern: "[^@\\s]+@[^@\\s]+\\.[^@\\s]+",
  },
  phone_number: {
    label: "phone",
    hint: "phoneHint",
    type: "tel",
    autoComplete: "tel",
    pattern: "[\\d\\s+\\(\\)\\.\\-]{6,25}",
  },
};

function Intro({
  fields,
  text,
  open,
  google,
  onDone,
}: {
  fields: ChatField[];
  text: WebChatText;
  open: boolean;
  /** Instead of filling it in. */
  google?: () => Promise<boolean>;
  onDone: (answers: VisitorDetails) => void;
}) {
  const first = useRef<HTMLInputElement>(null);
  useFocusOnOpen(first, open && !google);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const answers: VisitorDetails = {};
    for (const { name } of fields) {
      const answer = String(form.get(name) ?? "").trim();
      if (answer) answers[name] = answer;
    }
    onDone(answers);
  }

  return (
    <form className={styles.intro} onSubmit={submit}>
      <h2 className={styles.introTitle}>{text.formTitle}</h2>
      {google ? <GoogleButton text={text} verify={google} /> : null}
      {fields.map(({ name, required }, i) => {
        const { label, hint, ...input } = INPUTS[name];
        return (
          <label key={name} className={styles.label}>
            <span>
              {text[label]}
              {required ? null : <small> ({text.optional})</small>}
            </span>
            <input
              ref={i === 0 ? first : undefined}
              name={name}
              required={required}
              maxLength={100}
              // The browser says it when what they wrote isn't one.
              title={hint && text[hint]}
              className={styles.input}
              {...input}
            />
            {name === "phone_number" ? <small>{text.phoneHint}</small> : null}
          </label>
        );
      })}
      <button type="submit" className={google ? styles.second : styles.start}>
        {text.start}
      </button>
    </form>
  );
}

// --- Writing -----------------------------------------------------------------
/** The same limits as `app/domains/web_widget/service.py`. */
const FILE_MAX_BYTES = 10 * 1024 * 1024;
const FILES_MAX = 5;
const MESSAGE_MAX = 4000;
const ACCEPTED =
  "image/jpeg,image/png,image/gif,image/webp,audio/*,video/mp4,video/quicktime,video/webm," +
  ".pdf,.txt,.csv,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.odt,.ods";

function Composer({
  attachments,
  text,
  open,
  autoFocus,
  note,
  onTalk,
  onSend,
}: {
  attachments: boolean;
  text: WebChatText;
  open: boolean;
  autoFocus: boolean;
  note: string | null;
  /** Without it, only in writing. */
  onTalk?: () => void;
  onSend: ChatActions["send"];
}) {
  const [draft, setDraft] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  useFocusOnOpen(field, open);

  // As tall as what they wrote, up to the `max-height` of the styles.
  useLayoutEffect(() => {
    const area = field.current;
    if (!area) return;
    area.style.height = "auto";
    area.style.height = `${area.scrollHeight}px`;
  }, [draft]);

  function add(more: File[]) {
    const heavy = more.find((file) => file.size > FILE_MAX_BYTES);
    const all = [...files, ...more.filter((file) => file.size <= FILE_MAX_BYTES)];
    setFiles(all.slice(0, FILES_MAX));
    if (heavy) setProblem(named(text.fileTooLarge, heavy.name));
    else setProblem(all.length > FILES_MAX ? text.tooManyFiles : null);
  }

  const empty = !draft.trim() && files.length === 0;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (empty) return;
    onSend(draft.trim(), files);
    setDraft("");
    setFiles([]);
    setProblem(null);
  }

  return (
    <form className={styles.composer} onSubmit={submit}>
      {(problem ?? note) ? (
        <p role="alert" className={styles.problem}>
          {problem ?? note}
        </p>
      ) : null}
      {files.length > 0 ? (
        <ul className={styles.chosen}>
          {files.map((file, i) => (
            <li key={`${file.name}-${i}`}>
              <FileText size={16} aria-hidden />
              <span>{file.name}</span>
              <button
                type="button"
                aria-label={named(text.removeFile, file.name)}
                onClick={() => setFiles(files.filter((_, at) => at !== i))}
              >
                <X size={16} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className={styles.box}>
        {attachments ? (
          <>
            <button
              type="button"
              className={styles.attach}
              aria-label={text.attach}
              title={text.attach}
              onClick={() => picker.current?.click()}
            >
              <Paperclip size={20} aria-hidden />
            </button>
            <input
              ref={picker}
              type="file"
              multiple
              hidden
              accept={ACCEPTED}
              onChange={(event) => {
                add([...(event.target.files ?? [])]);
                // The same file again has to count as a change.
                event.target.value = "";
              }}
            />
          </>
        ) : null}
        <textarea
          ref={field}
          rows={1}
          value={draft}
          maxLength={MESSAGE_MAX}
          placeholder={text.write}
          aria-label={text.write}
          enterKeyHint="send"
          autoFocus={autoFocus}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            // While composing (Japanese, Korean) Enter picks the word.
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            submit();
          }}
          onPaste={(event) => {
            const pasted = [...event.clipboardData.files];
            if (!attachments || pasted.length === 0) return;
            event.preventDefault();
            add(pasted);
          }}
        />
        {onTalk ? (
          <button
            type="button"
            className={styles.talk}
            aria-label={text.talk}
            title={text.talk}
            onClick={onTalk}
          >
            <Mic size={20} aria-hidden />
          </button>
        ) : null}
        <button
          type="submit"
          className={styles.send}
          aria-label={text.send}
          disabled={empty}
          // Keeps the cursor, and a phone's keyboard, where they are.
          onMouseDown={(event) => event.preventDefault()}
        >
          <ArrowUp size={20} strokeWidth={2.5} aria-hidden />
        </button>
      </div>
    </form>
  );
}

// --- Below -------------------------------------------------------------------
function Footer({
  ai,
  text,
  verified,
  onVerify,
  onLeave,
  onEnd,
}: {
  ai: boolean;
  text: WebChatText;
  verified: boolean;
  onVerify?: () => void;
  onLeave?: () => void;
  onEnd?: () => Promise<void>;
}) {
  const [asking, setAsking] = useState<"end" | "leave" | null>(null);
  if (!ai && !onEnd && !onVerify && !verified) return null;
  // What they asked can stop making sense meanwhile: the team ended the chat.
  const question =
    asking === "end" && onEnd
      ? { ask: text.endConfirm, yes: text.endYes, no: text.endNo, act: onEnd }
      : asking === "leave" && verified && onLeave
        ? { ask: text.leaveConfirm, yes: text.leave, no: text.leaveNo, act: onLeave }
        : null;
  return (
    <footer className={styles.footer}>
      {question ? (
        <>
          <span role="alert">{question.ask}</span>
          <span className={styles.choice}>
            <button
              type="button"
              className={styles.action}
              onClick={() => {
                setAsking(null);
                void question.act();
              }}
            >
              {question.yes}
            </button>
            <button
              type="button"
              className={styles.action}
              // Where the question came from is where the cursor was.
              autoFocus
              onClick={() => setAsking(null)}
            >
              {question.no}
            </button>
          </span>
        </>
      ) : (
        <>
          {verified ? (
            <span className={styles.verified}>
              <BadgeCheck size={16} aria-hidden />
              {text.verified}
              {onLeave ? (
                <button type="button" className={styles.link} onClick={() => setAsking("leave")}>
                  {text.leave}
                </button>
              ) : null}
            </span>
          ) : onVerify ? (
            <button type="button" className={styles.action} onClick={onVerify}>
              <MailCheck size={16} aria-hidden />
              {text.verify}
            </button>
          ) : null}
          {onEnd ? (
            <button
              type="button"
              className={`${styles.action} ${styles.last}`}
              onClick={() => setAsking("end")}
            >
              {text.end}
            </button>
          ) : null}
          {ai ? <span className={styles.wide}>{text.aiNotice}</span> : null}
        </>
      )}
    </footer>
  );
}
