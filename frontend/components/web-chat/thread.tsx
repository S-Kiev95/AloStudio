import { FileText } from "lucide-react";
import { Fragment, type ReactNode, useEffect, useRef, useState } from "react";

import { INTL_TAGS, type Locale } from "@/lib/i18n/config";
import type { WebChatText } from "@/lib/i18n/web-chat";
import type { ChatAttachment, ChatMessage } from "@/lib/web-chat/api";
import { type ChatView, isOwn, type PendingMessage } from "@/lib/web-chat/chat";
import type { ChatSettings } from "@/lib/web-chat/settings";

import type { ChatActions } from "./chat-window";
import styles from "./web-chat.module.css";

/** `{name}` in a text. A function, because a file can be called `$&.pdf`. */
export const named = (text: string, name: string) => text.replace("{name}", () => name);

const GROUP_SECONDS = 5 * 60;

/** Everything said, oldest first. */
export function Thread({
  settings,
  text,
  locale,
  view,
  actions,
  welcome,
}: {
  settings: ChatSettings;
  text: WebChatText;
  locale: Locale;
  view: ChatView;
  actions: ChatActions;
  /** For whoever has just arrived: the greeting and what they can do. */
  welcome: ReactNode;
}) {
  const tag = INTL_TAGS[locale];
  const { messages, pending, typing } = view;
  const [reading, setReading] = useState(false);

  // The list hangs from its end (`column-reverse`), so new messages stay in
  // view and older ones load without moving it. Only when they write from
  // further up does it have to go back down.
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (pending.length > 0) scroller.current?.scrollTo({ top: 0 });
  }, [pending.length]);

  async function readOlder() {
    setReading(true);
    await actions.older();
    setReading(false);
  }

  const last = messages[messages.length - 1];
  const nobody =
    settings.closed && !view.loading && pending.length === 0 && (!last || isOwn(last));
  const writer = typing && typing.name === "" ? settings.title : typing?.name;

  return (
    <div
      ref={scroller}
      className={styles.scroller}
      data-fresh={(welcome && !view.loading) || undefined}
      tabIndex={0}
    >
      <div role="log" aria-label={text.thread} className={styles.thread}>
        {view.loading ? (
          <div aria-hidden className={`${styles.dots} ${styles.loading}`}>
            <i />
            <i />
            <i />
          </div>
        ) : view.hasOlder ? (
          <button
            type="button"
            className={styles.older}
            disabled={reading}
            onClick={() => void readOlder()}
          >
            {text.older}
          </button>
        ) : (
          (welcome ?? <Bubble first>{settings.greeting || text.greeting}</Bubble>)
        )}

        {messages.map((message, i) => {
          const day = dayBetween(messages[i - 1], message, tag);
          const first = Boolean(day) || !together(messages[i - 1], message);
          return (
            <Fragment key={message.id}>
              {day ? <p className={styles.day}>{day}</p> : null}
              <Bubble
                own={isOwn(message)}
                first={first}
                speaker={speakerOf(message, settings.title, text)}
                foot={
                  together(message, messages[i + 1] ?? (pending.length ? message : undefined))
                    ? null
                    : clock(message.created_at, tag)
                }
                files={message.attachments}
              >
                {message.call ? callLine(message.call, text) : message.content}
              </Bubble>
            </Fragment>
          );
        })}

        {pending.map((message, i) => (
          <Bubble
            key={message.key}
            own
            first={i === 0 && !(last && isOwn(last))}
            speaker={text.me}
            foot={
              message.failed ? (
                <Failure message={message} text={text} actions={actions} />
              ) : (
                text.sending
              )
            }
            files={message.files.map((file, id) => ({ id, name: file.name }))}
          >
            {message.content}
          </Bubble>
        ))}

        {typing ? (
          <div className={`${styles.message} ${styles.first}`}>
            {writer ? <p className={styles.speaker}>{writer}</p> : null}
            <div className={`${styles.bubble} ${styles.dots}`}>
              <span className={styles.hidden}>
                {writer ? named(text.typing, writer) : text.answering}
              </span>
              <i />
              <i />
              <i />
            </div>
          </div>
        ) : null}

        {nobody ? <p className={styles.notice}>{settings.closed_message || text.away}</p> : null}
        {view.status === "resolved" ? <p className={styles.notice}>{text.ended}</p> : null}
      </div>
    </div>
  );
}

function Bubble({
  own = false,
  first = false,
  speaker,
  foot,
  files = [],
  children,
}: {
  own?: boolean;
  /** Of several in a row from the same person. */
  first?: boolean;
  speaker?: string;
  foot?: ReactNode;
  /** Without an address: still here, on its way. */
  files?: (Pick<ChatAttachment, "name"> & { id: number | string; file_type?: string; url?: string })[];
  children: string;
}) {
  return (
    <div
      className={[styles.message, own && styles.own, first && styles.first]
        .filter(Boolean)
        .join(" ")}
    >
      {speaker && first ? (
        // Their own side of the window already says it is theirs.
        <p className={own ? styles.hidden : styles.speaker}>{speaker}</p>
      ) : null}
      {children ? (
        <p className={styles.bubble}>
          <Linked text={children} />
        </p>
      ) : null}
      {files.map((file) => (
        <Attached key={file.id} file={file} />
      ))}
      {foot ? <div className={styles.foot}>{foot}</div> : null}
    </div>
  );
}

function Attached({ file }: { file: { name: string; file_type?: string; url?: string } }) {
  const { name, url } = file;
  if (url && file.file_type === "image") {
    return (
      <a className={styles.picture} href={url} target="_blank" rel="noopener noreferrer">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={url} alt={name} />
      </a>
    );
  }
  if (url && file.file_type === "audio") {
    return <audio className={styles.audio} controls preload="metadata" src={url} />;
  }
  if (url && file.file_type === "video") {
    return <video className={styles.video} controls preload="metadata" src={url} />;
  }
  const chip = (
    <>
      <FileText size={18} aria-hidden />
      <span>{name}</span>
    </>
  );
  return url ? (
    <a className={styles.file} href={url} target="_blank" rel="noopener noreferrer">
      {chip}
    </a>
  ) : (
    <div className={styles.file}>{chip}</div>
  );
}

function Failure({
  message,
  text,
  actions,
}: {
  message: PendingMessage;
  text: WebChatText;
  actions: ChatActions;
}) {
  const { key, failed, files, uploaded } = message;
  // The one that was going up.
  const file = files[uploaded.length]?.name ?? "";
  let why = text.failed;
  let hopeless = true;
  if (failed?.status === 403) why = text.notAllowed;
  else if (failed?.status === 413) why = named(text.fileTooLarge, file);
  else if (failed?.code === "file_type") why = named(text.fileType, file);
  else {
    hopeless = false;
    if (failed?.status === 429 || failed?.code === "too_many_messages") why = text.tooMany;
  }
  return (
    <span role="alert" className={styles.failure}>
      {why}{" "}
      <button
        type="button"
        className={styles.link}
        onClick={() => (hopeless ? actions.discard(key) : actions.retry(key))}
      >
        {hopeless ? text.discard : text.retry}
      </button>
    </span>
  );
}

/** The answers are plain text; only the addresses in it are links. */
const LINK = /((?:https?:\/\/|www\.)[^\s<>"]*[^\s<>".,;:!?()[\]{}'»”])/gi;

function Linked({ text }: { text: string }) {
  return text.split(LINK).map((part, i) =>
    // `split` leaves what the group caught in the odd places.
    i % 2 === 1 ? (
      <a
        key={i}
        href={/^http/i.test(part) ? part : `https://${part}`}
        target="_blank"
        rel="noopener noreferrer nofollow"
      >
        {part}
      </a>
    ) : (
      part
    ),
  );
}

/** «Voice call · 1:05». */
function callLine({ seconds }: NonNullable<ChatMessage["call"]>, text: WebChatText): string {
  if (!seconds) return text.call;
  return `${text.call} · ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Who it says: somebody without a name speaks for the business. */
function speakerOf(
  message: ChatMessage,
  business: string,
  text: WebChatText,
): string | undefined {
  if (isOwn(message)) return text.me;
  const { sender } = message;
  if (sender?.type === "ai") return named(text.aiName, sender.name);
  return sender ? sender.name || business : undefined;
}

/** Same person, one right after the other. */
function together(a: ChatMessage | undefined, b: ChatMessage | undefined): boolean {
  return (
    a !== undefined &&
    b !== undefined &&
    isOwn(a) === isOwn(b) &&
    a.sender?.name === b.sender?.name &&
    (b.created_at ?? 0) - (a.created_at ?? 0) < GROUP_SECONDS
  );
}

const midnight = (seconds: number) => new Date(seconds * 1000).setHours(0, 0, 0, 0);

/** The day to write between two messages. A chat of today needs none. */
function dayBetween(
  previous: ChatMessage | undefined,
  { created_at: at }: ChatMessage,
  tag: string,
): string | null {
  if (!at) return null;
  const day = midnight(at);
  const today = midnight(Date.now() / 1000);
  if (previous?.created_at ? midnight(previous.created_at) === day : day === today) return null;
  const ago = Math.round((day - today) / 86_400_000);
  if (ago === 0 || ago === -1) {
    return new Intl.RelativeTimeFormat(tag, { numeric: "auto" }).format(ago, "day");
  }
  return new Date(day).toLocaleDateString(tag, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: new Date(day).getFullYear() === new Date().getFullYear() ? undefined : "numeric",
  });
}

function clock(at: number | null, tag: string): string {
  if (!at) return "";
  return new Date(at * 1000).toLocaleTimeString(tag, { hour: "numeric", minute: "2-digit" });
}
