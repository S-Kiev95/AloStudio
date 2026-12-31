"use client";

import { CardsView } from "@/components/instagram/cards-editor";
import { QuickRepliesView } from "@/components/instagram/quick-replies";
import {
  CircleDashed,
  Download,
  FileText,
  Film,
  Lock,
  MapPin,
  Paperclip,
  Pause,
  Play,
  SmilePlus,
  Trash2,
  UserRound,
  X,
} from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

import {
  MESSAGE_TYPE,
  type Message,
  type PendingMessage,
  useForgetPendingMessage,
  useSendMessage,
} from "@/lib/api/conversations";
import { clockTime } from "@/lib/time";
import { cn } from "@/lib/utils";
import { useLocale, useT } from "@/lib/i18n/provider";
import { Avatar } from "@/components/ui/avatar";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  CallPermissionNote,
  isCallPermissionMessage,
  isVoiceCallMessage,
  VoiceCallMessage,
} from "@/components/calls/voice-call-message";
import { CommerceMessage, isCommerceMessage } from "@/components/whatsapp/commerce-message";
import { PollMessage, isPollMessage } from "@/components/polls/poll-message";
import { FormMessage, isFormMessage } from "@/components/whatsapp-forms/form-message";

type Attachment = NonNullable<Message["attachments"]>[number];

/** Inline thumbnail that opens a full-screen lightbox on click. */
function ImageAttachment({ src }: { src: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-1 block cursor-zoom-in"
        aria-label={t("conversations.bubble.zoomImage")}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={src}
          alt={t("conversations.bubble.attachment")}
          loading="lazy"
          className="max-h-56 max-w-full rounded-md border border-glass object-contain"
        />
      </button>
      {open ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t("conversations.bubble.zoomedImage")}
          onClick={() => setOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center overscroll-contain bg-backdrop p-4"
        >
          <button
            type="button"
            aria-label={t("actions.close")}
            autoFocus
            onClick={() => setOpen(false)}
            className="absolute right-4 top-4 rounded-md bg-surface-2 p-2 text-fg hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
          >
            <X className="h-6 w-6" aria-hidden />
          </button>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={src}
            alt={t("conversations.bubble.attachment")}
            onClick={(e) => e.stopPropagation()}
            className="max-h-full max-w-full rounded-md object-contain"
          />
        </div>
      ) : null}
    </>
  );
}

/** The viewer for everything but photos (those get the whole screen): a
 * panel over the thread with a title bar (what it is, what can be done with
 * it) that closes on a click outside, the X or Escape. */
function MediaModal({
  icon,
  title,
  actions,
  onClose,
  children,
}: {
  icon: ReactNode;
  title: string;
  actions?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  const t = useT();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center overscroll-contain bg-backdrop p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-full w-full max-w-3xl flex-col overflow-hidden rounded-panel border border-glass bg-surface"
      >
        <div className="flex items-center justify-between gap-2 border-b border-glass py-1 pl-3 pr-1">
          <span className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-fg">
            {icon}
            <span className="truncate">{title}</span>
          </span>
          <span className="flex shrink-0 items-center">
            {actions}
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={t("actions.close")}
              autoFocus
              onClick={onClose}
            >
              <X className="h-5 w-5" aria-hidden />
            </Button>
          </span>
        </div>
        {children}
      </div>
    </div>
  );
}

/** Saves the file under its own name. Same-origin files download; an
 * outside link opens in a new tab instead of leaving the panel. */
function DownloadLink({ src, name }: { src: string; name?: string }) {
  const t = useT();
  return (
    <a
      href={src}
      download={name ?? ""}
      target="_blank"
      rel="noreferrer"
      aria-label={t("conversations.bubble.download")}
      title={t("conversations.bubble.download")}
      className={buttonVariants({ variant: "ghost", size: "icon" })}
    >
      <Download className="h-5 w-5" aria-hidden />
    </a>
  );
}

// A fixed, organic-looking bar pattern for the voice waveform (0..1 heights).
// Decorative — not the real amplitude envelope, but reads like WhatsApp's.
const WAVE = [
  0.4, 0.6, 0.85, 0.5, 0.7, 1, 0.45, 0.65, 0.9, 0.55, 0.35, 0.75, 0.5,
  0.85, 0.6, 0.3, 0.55, 0.95, 0.7, 0.45, 0.8, 0.5, 0.65, 0.4, 0.9, 0.6,
  0.35, 0.7, 0.5, 0.8,
];

function fmtTime(s: number): string {
  if (!Number.isFinite(s) || s < 0) return "0:00";
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60)
    .toString()
    .padStart(2, "0");
  return `${m}:${sec}`;
}

/** WhatsApp-style voice/audio player: round play button + seek bar + time,
 *  and below it what the note says once it has been transcribed (F8). */
export function AudioAttachment({
  src,
  transcript,
  seconds = 0,
}: {
  src: string;
  transcript?: string;
  /** Of a recording just made: Chrome's files don't say how long they are. */
  seconds?: number;
}) {
  const t = useT();
  const ref = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [cur, setCur] = useState(0);
  const [dur, setDur] = useState(seconds);

  function toggle() {
    const a = ref.current;
    if (!a) return;
    if (a.paused) void a.play();
    else a.pause();
  }

  function seek(e: React.MouseEvent<HTMLDivElement>) {
    const a = ref.current;
    if (!a || !dur) return;
    const rect = e.currentTarget.getBoundingClientRect();
    a.currentTime = Math.min(
      Math.max((e.clientX - rect.left) / rect.width, 0),
      1,
    ) * dur;
  }

  const pct = dur ? (cur / dur) * 100 : 0;

  return (
    <>
      <div className="mt-1 flex w-56 max-w-full items-center gap-2 rounded-pill bg-surface-2 px-2 py-1.5 text-fg">
        <audio
          ref={ref}
          src={src}
          preload="metadata"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onEnded={() => setPlaying(false)}
          onTimeUpdate={(e) => setCur(e.currentTarget.currentTime)}
          onLoadedMetadata={(e) => {
            const { duration } = e.currentTarget;
            setDur(Number.isFinite(duration) ? duration : seconds);
          }}
        >
          <track kind="captions" />
        </audio>
        <button
          type="button"
          onClick={toggle}
          aria-label={playing ? t("conversations.bubble.pause") : t("conversations.bubble.play")}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neon text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
        >
          {playing ? (
            <Pause className="h-4 w-4" aria-hidden />
          ) : (
            <Play className="h-4 w-4 translate-x-[1px]" aria-hidden />
          )}
        </button>
        <div
          onClick={seek}
          className="flex h-7 min-w-0 flex-1 cursor-pointer items-center justify-between"
        >
          {WAVE.map((h, i) => (
            <span
              key={i}
              style={{ height: `${Math.max(h * 100, 14)}%` }}
              className={cn(
                "w-[2px] rounded-full",
                i / WAVE.length < pct / 100 ? "bg-neon" : "bg-border-strong",
              )}
            />
          ))}
        </div>
        <span className="shrink-0 font-numeric text-[10px] tabular-nums text-fg-muted">
          {fmtTime(cur > 0 ? cur : dur)}
        </span>
      </div>
      {transcript ? (
        <p className="mt-1 w-56 max-w-full whitespace-pre-wrap text-xs text-fg-muted">
          <span className="font-medium text-fg">{t("conversations.bubble.transcript")}: </span>
          {transcript}
        </p>
      ) : null}
    </>
  );
}

/** Location bubble: a cropped OSM preview that opens a full interactive map
 * in a modal on click. */
function LocationAttachment({
  lat,
  lng,
  title,
}: {
  lat: number;
  lng: number;
  title?: string;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const label = title || `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  const maps = `https://www.google.com/maps?q=${lat},${lng}`;
  const bboxFor = (d: number) =>
    `${lng - d},${lat - d},${lng + d},${lat + d}`;
  const embed = (d: number) =>
    `https://www.openstreetmap.org/export/embed.html?bbox=${bboxFor(d)}&layer=mapnik&marker=${lat},${lng}`;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={t("conversations.bubble.seeLocation", { label })}
        className="mt-1 block w-56 max-w-full cursor-pointer overflow-hidden rounded-md border border-glass text-left"
      >
        {/* Taller than its clip window so OSM's attribution/donation footer
            is cropped out; OSM is credited in the modal. */}
        <div className="relative h-28 w-full overflow-hidden">
          <iframe
            src={embed(0.004)}
            title={t("conversations.bubble.location")}
            loading="lazy"
            className="pointer-events-none absolute inset-x-0 top-0 h-44 w-full border-0"
          />
        </div>
        <span className="flex items-center gap-1.5 bg-surface px-2 py-1.5 text-xs font-medium text-lit">
          <MapPin className="h-3 w-3 shrink-0" aria-hidden />
          <span className="truncate">{label}</span>
        </span>
      </button>

      {open ? (
        <MediaModal
          icon={<MapPin className="h-4 w-4 shrink-0 text-lit" aria-hidden />}
          title={label}
          onClose={() => setOpen(false)}
        >
          <iframe
            src={embed(0.01)}
            title={t("conversations.bubble.map")}
            className="h-[60vh] w-full border-0"
          />
          <a
            href={maps}
            target="_blank"
            rel="noreferrer"
            className="border-t border-glass bg-surface px-3 py-2 text-center text-xs font-medium text-lit hover:underline"
          >
            {t("conversations.bubble.openInMaps")}
          </a>
        </MediaModal>
      ) : null}
    </>
  );
}

/** Video bubble: its first frame with a play button; it plays in the
 * viewer, big. */
function VideoAttachment({ src }: { src: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={t("conversations.bubble.playVideo")}
        className="group/video relative mt-1 block overflow-hidden rounded-md border border-glass bg-backdrop"
      >
        {/* #t=0.1: Safari paints no frame for a video still at 0. */}
        <video
          src={`${src}#t=0.1`}
          preload="metadata"
          muted
          playsInline
          className="pointer-events-none block max-h-56 max-w-full"
        >
          <track kind="captions" />
        </video>
        <span className="absolute inset-0 flex items-center justify-center">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-backdrop/70 text-white transition-transform duration-200 group-hover/video:scale-105">
            <Play className="h-5 w-5 translate-x-[1px]" aria-hidden />
          </span>
        </span>
      </button>
      {open ? (
        <MediaModal
          icon={<Film className="h-4 w-4 shrink-0 text-lit" aria-hidden />}
          title={t("conversations.bubble.video")}
          actions={<DownloadLink src={src} />}
          onClose={() => setOpen(false)}
        >
          <video controls autoPlay src={src} className="max-h-[75vh] w-full bg-backdrop">
            <track kind="captions" />
          </video>
        </MediaModal>
      ) : null}
    </>
  );
}

const IMAGE_EXTENSIONS = new Set(["jpg", "jpeg", "png", "gif", "webp"]);

/** A document: its name and type in the bubble. The viewer shows a PDF or
 * an image as it is, and offers the download for anything else. */
function FileAttachment({
  src,
  name,
  extension,
}: {
  src: string;
  name?: string;
  extension?: string;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const ext = (extension || name?.split(".").pop() || "").toLowerCase();
  const title = name || t("conversations.bubble.document");
  const icon = <FileText className="h-4 w-4 shrink-0 text-lit" aria-hidden />;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={t("conversations.bubble.openFile", { name: title })}
        className="mt-1 flex w-56 max-w-full items-center gap-2 rounded-md border border-glass bg-surface px-2 py-1.5 text-left text-fg hover:bg-hover-glass"
      >
        <FileText className="h-5 w-5 shrink-0 text-lit" aria-hidden />
        <span className="min-w-0">
          <span className="block truncate text-xs font-medium">{title}</span>
          {ext ? (
            <span className="block text-[10px] uppercase text-fg-muted">{ext}</span>
          ) : null}
        </span>
      </button>
      {open ? (
        <MediaModal
          icon={icon}
          title={title}
          actions={<DownloadLink src={src} name={name} />}
          onClose={() => setOpen(false)}
        >
          {ext === "pdf" ? (
            <iframe src={src} title={title} className="h-[75vh] w-full border-0 bg-surface-2" />
          ) : IMAGE_EXTENSIONS.has(ext) ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={src} alt={title} className="max-h-[75vh] w-full object-contain" />
          ) : (
            <div className="flex flex-col items-center gap-4 px-6 py-10 text-center">
              <p className="text-sm text-fg-muted">{t("conversations.bubble.noPreview")}</p>
              <a
                href={src}
                download={name ?? ""}
                target="_blank"
                rel="noreferrer"
                className={buttonVariants({ variant: "secondary", size: "sm" })}
              >
                <Download className="h-4 w-4" aria-hidden />
                {t("conversations.bubble.download")}
              </a>
            </div>
          )}
        </MediaModal>
      ) : null}
    </>
  );
}

/** A shared contact card: the name and the phone, as WhatsApp shows it. */
function ContactAttachment({ att }: { att: Attachment }) {
  const t = useT();
  const meta = att.meta ?? {};
  const name =
    meta.name ||
    [meta.firstName, meta.lastName].filter(Boolean).join(" ") ||
    t("conversations.bubble.contact");

  return (
    <div className="mt-1 flex w-56 max-w-full items-center gap-2 rounded-md border border-glass bg-surface px-2 py-1.5 text-fg">
      <UserRound className="h-5 w-5 shrink-0 text-lit" aria-hidden />
      <span className="min-w-0">
        <span className="block truncate text-xs font-medium">{name}</span>
        {att.fallback_title ? (
          <span className="block truncate font-numeric text-[11px] tabular-nums text-fg-muted">
            {att.fallback_title}
          </span>
        ) : null}
      </span>
    </div>
  );
}

/**
 * Instagram keeps its own file_types for a shared post / story / mention,
 * but they still carry a real downloaded blob — show the media instead of a
 * bare download link. Which player to use comes from the extension.
 */
const IG_MEDIA_TYPES = new Set([
  "ig_post",
  "ig_story",
  "share",
  "story_mention",
]);
const VIDEO_EXTENSIONS = new Set(["mp4", "mov", "webm", "m4v"]);

function AttachmentView({ att }: { att: Attachment }) {
  const t = useT();
  // Location carries coordinates, not a blob — render an embedded map.
  if (att.file_type === "location") {
    const lat = att.coordinates_lat;
    const lng = att.coordinates_long;
    if (lat == null || lng == null) return null;
    return (
      <LocationAttachment lat={lat} lng={lng} title={att.fallback_title} />
    );
  }
  // A contact card is a name and a phone, no file.
  if (att.file_type === "contact") return <ContactAttachment att={att} />;
  if (!att.data_url) return null;

  const isIgMedia = att.file_type ? IG_MEDIA_TYPES.has(att.file_type) : false;
  const isVideo =
    att.file_type === "video" ||
    (isIgMedia && !!att.extension && VIDEO_EXTENSIONS.has(att.extension));

  if (att.file_type === "image" || (isIgMedia && !isVideo)) {
    return <ImageAttachment src={att.data_url} />;
  }
  if (att.file_type === "audio") {
    return <AudioAttachment src={att.data_url} transcript={att.transcribed_text} />;
  }
  if (isVideo) return <VideoAttachment src={att.data_url} />;
  if (att.file_type === "file") {
    return (
      <FileAttachment src={att.data_url} name={att.fallback_title} extension={att.extension} />
    );
  }
  return (
    <a
      href={att.data_url}
      target="_blank"
      rel="noreferrer"
      className="mt-1 flex items-center gap-1.5 rounded-md border border-glass bg-surface px-2 py-1 text-xs font-medium text-lit hover:underline"
    >
      <Paperclip className="h-3 w-3 shrink-0" aria-hidden />
      {t("conversations.bubble.download")}
    </a>
  );
}

// One to three emoji and nothing else: shown big, as WhatsApp does.
const EMOJI_ONLY =
  /^(?:(?:\p{Regional_Indicator}{2}|\p{Extended_Pictographic}(?:\p{Emoji_Modifier}|\uFE0F|\u200D\p{Extended_Pictographic})*)\s*){1,3}$/u;

/** Who reacted with what (WhatsApp: one each, the contact and the business). */
function reactionsOf(message: Message): string[] {
  const reactions = message.content_attributes?.reactions;
  if (!reactions || typeof reactions !== "object") return [];
  return Object.values(reactions as Record<string, unknown>).filter(
    (emoji): emoji is string => typeof emoji === "string" && emoji !== "",
  );
}

/**
 * One message in the thread. Outgoing = right + primary; incoming = left +
 * neutral surface; activity = centered system note; private notes get their
 * own warning border + lock. Author and time render underneath each bubble.
 */
export function MessageBubble({
  message,
  contactName,
  onDelete,
  onReact,
  reactError,
  footer,
}: {
  message: Message;
  contactName?: string;
  onDelete?: (id: number) => void;
  /** F21: react from the account; an empty emoji takes it back. */
  onReact?: (id: number, emoji: string) => void;
  /** Why the last reaction on this message didn't go out. */
  reactError?: string | null;
  /** Replaces the author and time under the bubble. */
  footer?: ReactNode;
}) {
  const locale = useLocale();
  const t = useT();
  if (message.message_type === MESSAGE_TYPE.activity) {
    return (
      <div className="my-2 text-center text-xs text-fg-muted">
        {message.content}
      </div>
    );
  }

  const outgoing = message.message_type === MESSAGE_TYPE.outgoing;
  const isPrivate = message.private;
  const deleted = message.content_attributes?.deleted === true;
  const canDelete = Boolean(onDelete) && !deleted;
  // F21: the story a contact replied to goes on top, before their text.
  const storyAtt = message.content_attributes?.story_reply
    ? message.attachments?.find((att) => att.file_type === "ig_story")
    : undefined;
  const canReact = Boolean(onReact) && !deleted && !isPrivate && Boolean(message.source_id);
  const ownReaction =
    typeof message.content_attributes?.reactions === "object" && message.content_attributes?.reactions
      ? ((message.content_attributes.reactions as Record<string, string>).business ?? "")
      : "";

  const author =
    message.sender?.name?.trim() || (!outgoing ? contactName?.trim() : "");
  const isMcp = outgoing && message.additional_attributes?.via === "mcp";
  const mcpAppName = isMcp
    ? String(message.additional_attributes?.app_name || "MCP")
    : "";
  const mcpSender =
    author ||
    (typeof message.additional_attributes?.sender_name === "string"
      ? message.additional_attributes.sender_name.trim()
      : "");
  const authorLabel = isMcp
    ? mcpSender
      ? t("conversations.bubble.sentByVia", {
          author: mcpSender,
          app: mcpAppName,
        })
      : t("conversations.bubble.sentVia", { app: mcpAppName })
    : author;
  const time = clockTime(message.created_at, locale);
  // Written by AloStudio's AI (agente-ia, 2b), the only bot that sends
  // as itself (webhook bots reply through the API).
  const fromBot = message.sender_type === "AgentBot" || message.sender?.type === "agent_bot";
  // The contact's is at the top of the conversation.
  const photo = outgoing ? message.sender?.thumbnail : undefined;
  const edited = message.content_attributes?.edited === true;
  const scheduled = Boolean(message.content_attributes?.scheduled_message_id);
  const flow = message.content_attributes?.flow;
  const caption = [
    authorLabel,
    fromBot ? t("aiAgent.tag") : "",
    flow ? t("conversations.bubble.flow", { name: flow.name }) : "",
    time,
    scheduled ? t("conversations.bubble.scheduled") : "",
    edited ? t("conversations.bubble.edited") : "",
  ]
    .filter(Boolean)
    .join(" · ");
  const reactions = reactionsOf(message);
  // A shared contact's text is the names its cards already show.
  const showsCards = message.attachments?.some((att) => att.file_type === "contact");
  const unsupported =
    !message.content && message.content_attributes?.is_unsupported === true;

  return (
    <div
      className={cn(
        "group flex flex-col",
        outgoing ? "items-end" : "items-start",
      )}
    >
      <div className="flex max-w-[80%] items-center gap-1.5">
        {/* Delete on the left for outgoing (bubble is right-aligned). */}
        {canDelete && outgoing ? (
          <DeleteButton onClick={() => onDelete?.(message.id)} />
        ) : null}
        <div
          className={cn(
            "min-w-0 px-3.5 py-2 text-sm",
            // Directional bubbles: incoming on neutral surface, outgoing in
            // primary color, private notes with distinct warning framing.
            isPrivate
              ? "rounded-panel border border-warning bg-surface-2 text-fg"
              : outgoing
                ? "rounded-panel rounded-br-sm bg-primary text-primary-fg"
                : "rounded-panel rounded-bl-sm border border-glass bg-surface-2 text-fg",
          )}
        >
          {isPrivate ? (
            <span className="mb-1 flex items-center gap-1 text-xs font-medium text-warning">
              <Lock className="h-3 w-3" aria-hidden /> {t("conversations.composer.privateNote")}
            </span>
          ) : null}
          {deleted ? (
            <p
              className={cn(
                "flex items-center gap-1.5 italic",
                outgoing && !isPrivate ? "opacity-85" : "text-fg-muted",
              )}
            >
              <Trash2 className="h-3 w-3 shrink-0" aria-hidden />
              {message.content || t("conversations.bubble.deleted")}
            </p>
          ) : (
            <>
              <StoryHeader message={message} />
              {storyAtt ? <AttachmentView att={storyAtt} /> : null}
              {isVoiceCallMessage(message) ? (
                <VoiceCallMessage message={message} />
              ) : isCallPermissionMessage(message) ? (
                <CallPermissionNote message={message} />
              ) : isCommerceMessage(message) ? (
                <CommerceMessage message={message} />
              ) : isPollMessage(message) ? (
                <PollMessage message={message} />
              ) : isFormMessage(message) ? (
                <FormMessage message={message} />
              ) : unsupported ? (
                <p
                  className={cn(
                    "italic",
                    outgoing && !isPrivate ? "opacity-85" : "text-fg-muted",
                  )}
                >
                  {t("conversations.bubble.unsupported")}
                </p>
              ) : message.content && !showsCards ? (
                <p
                  className={cn(
                    "whitespace-pre-wrap break-words",
                    EMOJI_ONLY.test(message.content.trim()) && "text-3xl leading-tight",
                  )}
                >
                  {message.content}
                </p>
              ) : null}
              <CardsView message={message} />
              <QuickRepliesView message={message} />
              {message.attachments
                ?.filter((att) => att !== storyAtt)
                .map((att) => <AttachmentView key={att.id} att={att} />)}
            </>
          )}
        </div>
        {canDelete && !outgoing ? (
          <DeleteButton onClick={() => onDelete?.(message.id)} />
        ) : null}
        {canReact ? (
          <ReactButton
            current={ownReaction}
            onPick={(emoji) => onReact?.(message.id, emoji === ownReaction ? "" : emoji)}
          />
        ) : null}
      </div>
      {reactError ? (
        <span role="alert" className="mt-1 max-w-[80%] text-[11px] text-danger">
          {reactError}
        </span>
      ) : null}
      {reactions.length > 0 && !deleted ? (
        <span
          role="img"
          aria-label={t("conversations.bubble.reactions", { emojis: reactions.join(" ") })}
          className={cn(
            "-mt-1.5 rounded-pill border border-glass bg-surface-2 px-1.5 text-sm leading-6",
            outgoing ? "mr-2" : "ml-2",
          )}
        >
          {reactions.join(" ")}
        </span>
      ) : null}
      {footer ??
        (caption ? (
          <span
            className={cn(
              "mt-1 font-numeric text-[11px] tabular-nums text-fg-muted",
              outgoing ? "text-right" : "text-left",
              photo && "flex items-center gap-1.5",
            )}
          >
            {photo ? <Avatar name={author ?? ""} src={photo} size="xs" /> : null}
            {caption}
          </span>
        ) : null)}
      {!footer && message.status === "failed" ? (
        <span role="alert" className="mt-1 max-w-[80%] text-right text-[11px] text-danger">
          {t("conversations.bubble.notSent")}
          {typeof message.content_attributes?.external_error === "string"
            ? `: ${message.content_attributes.external_error}`
            : "."}
        </span>
      ) : null}
    </div>
  );
}

/** A message just written: in the thread at once, while it goes out. */
export function PendingMessageBubble({
  accountId,
  displayId,
  pending,
}: {
  accountId: string;
  displayId: number;
  pending: PendingMessage;
}) {
  const t = useT();
  const send = useSendMessage(accountId, displayId);
  const forget = useForgetPendingMessage();
  const { input } = pending;
  const files = input.attachments?.length ?? 0;
  const filesLabel =
    files === 1
      ? t("conversations.bubble.oneAttachment")
      : t("conversations.bubble.manyAttachments", { count: files });

  return (
    <MessageBubble
      message={{
        id: -pending.mutationId,
        content: input.content || `📎 ${filesLabel}`,
        message_type: MESSAGE_TYPE.outgoing,
        content_type: "text",
        status: pending.failed ? "failed" : "sending",
        created_at: pending.submittedAt / 1000,
        private: Boolean(input.isPrivate),
      }}
      footer={
        pending.failed ? (
          <span role="alert" className="mt-1 text-right text-[11px] text-danger">
            {pending.error || t("conversations.composer.sendFailed")}{" "}
            <button
              type="button"
              className="font-medium underline"
              onClick={() => {
                forget(pending.mutationId);
                send.mutate(input);
              }}
            >
              {t("actions.retry")}
            </button>{" "}
            <button
              type="button"
              className="font-medium underline"
              onClick={() => forget(pending.mutationId)}
            >
              {t("actions.discard")}
            </button>
          </span>
        ) : (
          <span className="mt-1 text-right text-[11px] text-fg-muted">
            {files && input.content
              ? t("conversations.bubble.sendingWith", { files: filesLabel })
              : t("conversations.bubble.sending")}
          </span>
        )
      }
    />
  );
}

/** F21: what an Instagram message was about — a reply to one of the
 *  account's stories, or a mention in the contact's own story. */
function StoryHeader({ message }: { message: Message }) {
  const t = useT();
  const reply = message.content_attributes?.story_reply as { unavailable?: boolean } | undefined;
  const mention = message.attachments?.some((att) => att.file_type === "story_mention");
  if (!reply && !mention) return null;
  const text = reply
    ? reply.unavailable
      ? t("conversations.bubble.storyReplyGone")
      : t("conversations.bubble.storyReply")
    : t("conversations.bubble.storyMention");
  return (
    <span className="mb-1 flex items-center gap-1 text-[11px] font-medium opacity-80">
      <CircleDashed className="h-3 w-3 shrink-0" aria-hidden />
      {text}
    </span>
  );
}

/** The emojis offered to react with; Instagram takes any. */
export const REACTION_CHOICES = ["❤️", "😂", "😮", "😢", "😡", "👍"];

/** Hover-revealed reaction picker (F21: Instagram). Picking the emoji
 *  already there takes it back. */
function ReactButton({ current, onPick }: { current: string; onPick: (emoji: string) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <div className="relative shrink-0">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={t("conversations.bubble.react")}
        title={t("conversations.bubble.react")}
        className={cn(
          "rounded-md p-1 text-fg-muted transition hover:bg-hover-glass hover:text-fg focus-visible:opacity-100 group-hover:opacity-100",
          open ? "opacity-100" : "opacity-0",
        )}
      >
        <SmilePlus className="h-3.5 w-3.5" aria-hidden />
      </button>
      {open ? (
        <div
          role="menu"
          aria-label={t("conversations.bubble.react")}
          className="absolute bottom-full left-1/2 z-10 mb-1 flex -translate-x-1/2 gap-0.5 rounded-pill border border-glass bg-surface-2 p-1 shadow-lg"
        >
          {REACTION_CHOICES.map((emoji) => (
            <button
              key={emoji}
              type="button"
              role="menuitem"
              aria-label={
                emoji === current
                  ? t("conversations.bubble.unreactWith", { emoji })
                  : t("conversations.bubble.reactWith", { emoji })
              }
              onClick={() => {
                setOpen(false);
                onPick(emoji);
              }}
              className={cn(
                "rounded-full px-1.5 text-lg leading-7 transition hover:scale-110",
                emoji === current && "bg-focused",
              )}
            >
              {emoji}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/** Hover-revealed delete affordance next to a message bubble. */
function DeleteButton({ onClick }: { onClick: () => void }) {
  const t = useT();
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={t("conversations.bubble.delete")}
      title={t("conversations.bubble.delete")}
      className="shrink-0 rounded-md p-1 text-fg-muted opacity-0 transition hover:bg-hover-glass hover:text-danger focus-visible:opacity-100 group-hover:opacity-100"
    >
      <Trash2 className="h-3.5 w-3.5" aria-hidden />
    </button>
  );
}
