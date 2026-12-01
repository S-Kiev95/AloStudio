"use client";

import { Lock, MapPin, Paperclip, Pause, Play, Trash2, X } from "lucide-react";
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
import {
  CallPermissionNote,
  isCallPermissionMessage,
  isVoiceCallMessage,
  VoiceCallMessage,
} from "@/components/calls/voice-call-message";
import { CommerceMessage, isCommerceMessage } from "@/components/whatsapp/commerce-message";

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
function AudioAttachment({ src, transcript }: { src: string; transcript?: string }) {
  const t = useT();
  const ref = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [cur, setCur] = useState(0);
  const [dur, setDur] = useState(0);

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
          onLoadedMetadata={(e) => setDur(e.currentTarget.duration)}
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
        <div
          role="dialog"
          aria-modal="true"
          onClick={() => setOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-backdrop p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="flex w-full max-w-2xl flex-col overflow-hidden rounded-panel border border-glass bg-surface shadow-menu"
          >
            <div className="flex items-center justify-between gap-2 border-b border-glass px-3 py-2">
              <span className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-fg">
                <MapPin className="h-4 w-4 shrink-0 text-lit" aria-hidden />
                <span className="truncate">{label}</span>
              </span>
              <button
                type="button"
                aria-label={t("actions.close")}
                onClick={() => setOpen(false)}
                className="rounded-md p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
              >
                <X className="h-5 w-5" aria-hidden />
              </button>
            </div>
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
          </div>
        </div>
      ) : null}
    </>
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
  if (isVideo) {
    return (
      <video
        controls
        src={att.data_url}
        className="mt-1 max-h-56 max-w-full rounded-md border border-glass"
      >
        <track kind="captions" />
      </video>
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

/**
 * One message in the thread. Outgoing = right + primary; incoming = left +
 * neutral surface; activity = centered system note; private notes get their
 * own warning border + lock. Author and time render underneath each bubble.
 */
export function MessageBubble({
  message,
  contactName,
  onDelete,
  footer,
}: {
  message: Message;
  contactName?: string;
  onDelete?: (id: number) => void;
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
  const fromBot = message.sender_type === "AgentBot";
  const caption = [authorLabel, fromBot ? t("aiAgent.tag") : "", time]
    .filter(Boolean)
    .join(" · ");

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
              {isVoiceCallMessage(message) ? (
                <VoiceCallMessage message={message} />
              ) : isCallPermissionMessage(message) ? (
                <CallPermissionNote message={message} />
              ) : isCommerceMessage(message) ? (
                <CommerceMessage message={message} />
              ) : message.content ? (
                <p className="whitespace-pre-wrap break-words">
                  {message.content}
                </p>
              ) : null}
              {message.attachments?.map((att) => (
                <AttachmentView key={att.id} att={att} />
              ))}
            </>
          )}
        </div>
        {canDelete && !outgoing ? (
          <DeleteButton onClick={() => onDelete?.(message.id)} />
        ) : null}
      </div>
      {footer ??
        (caption ? (
          <span
            className={cn(
              "mt-1 font-numeric text-[11px] tabular-nums text-fg-muted",
              outgoing ? "text-right" : "text-left",
            )}
          >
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
