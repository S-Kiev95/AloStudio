"use client";

import { ArrowUp, ImagePlus, Mic, Square, X } from "lucide-react";
import { type Dispatch, type SetStateAction, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n/provider";

const MAX_CHARS = 4000;
const SHOW_COUNTER_FROM = 3500;
const MAX_TEXTAREA_HEIGHT_PX = 144; // ~6 lines
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];
const IMAGE_MAX_BYTES = 5 * 1024 * 1024;
// A voice question, not a voice note: a minute is plenty.
const RECORD_MAX_SECONDS = 60;

export type AgentAttached = { dataUrl: string; label: string };
/** What goes with the text: a screenshot and/or a voice question. */
export type AgentMedia = { image?: AgentAttached; audio?: AgentAttached };

function asDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

export function AgentComposer({
  value,
  onChange,
  onSubmit,
  disabled = false,
  isBusy = false,
  error,
  media = {},
  onMediaChange,
  mediaEnabled = false,
  voiceEnabled = false,
}: {
  value: string;
  onChange: (next: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
  isBusy?: boolean;
  error: string | null;
  media?: AgentMedia;
  onMediaChange?: Dispatch<SetStateAction<AgentMedia>>;
  /** The installation can read screenshots (status.media). */
  mediaEnabled?: boolean;
  /** …and hear voice questions (status.voice). */
  voiceEnabled?: boolean;
}) {
  const t = useT();
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const secondsRef = useRef(0);
  const [recordingFor, setRecordingFor] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const withImage = mediaEnabled && Boolean(onMediaChange);
  const withVoice = voiceEnabled && Boolean(onMediaChange);
  const recording = recordingFor !== null;

  // Seconds counter while recording; it stops by itself at the limit.
  useEffect(() => {
    if (recordingFor === null) return;
    secondsRef.current = recordingFor;
    if (recordingFor >= RECORD_MAX_SECONDS) {
      recorderRef.current?.stop();
      return;
    }
    const id = window.setTimeout(
      () => setRecordingFor((s) => (s === null ? s : s + 1)),
      1000,
    );
    return () => window.clearTimeout(id);
  }, [recordingFor]);

  // Leaving the chat while recording lets go of the microphone.
  useEffect(
    () => () => {
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.onstop = null;
        recorder.stop();
        recorder.stream.getTracks().forEach((track) => track.stop());
      }
    },
    [],
  );

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    if (!value) {
      el.style.height = "";
      return;
    }
    el.style.height = "auto";
    if (el.scrollHeight > 0) {
      el.style.height = `${Math.min(el.scrollHeight, MAX_TEXTAREA_HEIGHT_PX)}px`;
    }
  }, [value]);

  async function takeImage(file: File | null | undefined) {
    if (!file || !onMediaChange) return;
    if (!IMAGE_TYPES.includes(file.type)) {
      setProblem(t("helpAssistant.problems.media_type"));
      return;
    }
    if (file.size > IMAGE_MAX_BYTES) {
      setProblem(t("helpAssistant.problems.media_size"));
      return;
    }
    setProblem(null);
    const image = {
      dataUrl: await asDataUrl(file),
      label: file.name || t("helpAssistant.screenshot"),
    };
    onMediaChange((m) => ({ ...m, image }));
  }

  async function startRecording() {
    if (!onMediaChange) return;
    setProblem(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setProblem(t("helpAssistant.problems.microphone"));
      return;
    }
    const recorder = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      const seconds = Math.max(1, secondsRef.current);
      setRecordingFor(null);
      recorderRef.current = null;
      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      const audio = {
        dataUrl: await asDataUrl(blob),
        label: t("helpAssistant.audioLabel", { seconds: String(seconds) }),
      };
      onMediaChange((m) => ({ ...m, audio }));
    };
    recorderRef.current = recorder;
    recorder.start();
    setRecordingFor(0);
  }

  const attached: Array<["image" | "audio", AgentAttached]> = [];
  if (media.image) attached.push(["image", media.image]);
  if (media.audio) attached.push(["audio", media.audio]);

  const charCount = Array.from(value).length;
  const overLimit = charCount > MAX_CHARS;
  const canSend =
    !disabled &&
    !isBusy &&
    !recording &&
    (value.trim().length > 0 || attached.length > 0) &&
    !overLimit;
  const shownError = problem ?? error;

  return (
    <div className="shrink-0 border-t border-glass bg-surface p-3">
      {shownError ? (
        <p role="alert" className="mb-2 text-xs text-danger">
          {shownError}
        </p>
      ) : null}

      {attached.length || recording ? (
        <div className="mb-2 flex flex-wrap gap-1.5 text-xs">
          {recording ? (
            <span className="inline-flex items-center gap-1 px-1 text-danger" role="status">
              <span className="h-2 w-2 animate-pulse rounded-full bg-danger-solid" aria-hidden />
              {t("helpAssistant.recording", { seconds: String(recordingFor) })}
            </span>
          ) : null}
          {attached.map(([kind, item]) => (
            <span
              key={kind}
              className="inline-flex max-w-[14rem] items-center gap-1 rounded-pill border border-glass bg-field px-2 py-0.5"
            >
              <span className="truncate">{item.label}</span>
              <button
                type="button"
                onClick={() =>
                  onMediaChange?.((m) => ({ ...m, [kind]: undefined }))
                }
                aria-label={t("helpAssistant.remove", { item: item.label })}
                className="relative inline-flex h-5 w-5 items-center justify-center rounded-full text-fg-muted after:absolute after:-inset-3 after:content-[''] hover:text-fg"
              >
                <X className="h-3 w-3" aria-hidden />
              </button>
            </span>
          ))}
        </div>
      ) : null}

      <div className="flex items-end gap-2">
        {withImage ? (
          <>
            <input
              ref={fileRef}
              type="file"
              accept={IMAGE_TYPES.join(",")}
              className="hidden"
              tabIndex={-1}
              aria-label={t("helpAssistant.attachImage")}
              onChange={(e) => {
                void takeImage(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <Button
              type="button"
              variant="ghost"
              size="icon"
              disabled={disabled}
              onClick={() => fileRef.current?.click()}
              aria-label={t("helpAssistant.attachImage")}
              title={t("helpAssistant.attachImage")}
              className="h-11 w-11 shrink-0 text-fg-muted"
            >
              <ImagePlus className="h-4 w-4" aria-hidden />
            </Button>
          </>
        ) : null}
        {withVoice ? (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            disabled={disabled}
            onClick={() =>
              recording ? recorderRef.current?.stop() : void startRecording()
            }
            aria-label={
              recording ? t("helpAssistant.stopRecording") : t("helpAssistant.record")
            }
            title={recording ? t("helpAssistant.stopRecording") : t("helpAssistant.record")}
            aria-pressed={recording}
            className={cn(
              "h-11 w-11 shrink-0",
              recording ? "text-danger" : "text-fg-muted",
            )}
          >
            {recording ? (
              <Square className="h-4 w-4" aria-hidden />
            ) : (
              <Mic className="h-4 w-4" aria-hidden />
            )}
          </Button>
        ) : null}
        <Textarea
          ref={textareaRef}
          rows={1}
          value={value}
          disabled={disabled}
          aria-invalid={overLimit || undefined}
          aria-label={t("agent.composer.label")}
          placeholder={
            disabled
              ? t("agent.composer.unavailable")
              : t("agent.composer.placeholder")
          }
          onChange={(e) => onChange(e.target.value)}
          onPaste={(e) => {
            if (!withImage) return;
            const file = [...e.clipboardData.files].find((f) =>
              f.type.startsWith("image/"),
            );
            if (file) {
              e.preventDefault();
              void takeImage(file);
            }
          }}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              if (canSend) {
                onSubmit();
              }
            }
          }}
          className="max-h-36 min-h-[44px] flex-1 overflow-y-auto py-2.5"
        />

        <Button
          type="button"
          variant="ai"
          size="icon"
          aria-label={t("agent.composer.send")}
          disabled={!canSend}
          onClick={onSubmit}
          className="h-11 w-11 shrink-0"
        >
          <ArrowUp className="h-4 w-4" aria-hidden />
        </Button>
      </div>

      {charCount >= SHOW_COUNTER_FROM ? (
        <div className="mt-1.5 flex justify-end">
          <span
            className={cn(
              "font-numeric text-xs tabular-nums",
              overLimit ? "font-medium text-danger" : "text-fg-muted",
            )}
          >
            {charCount}/{MAX_CHARS}
          </span>
        </div>
      ) : null}
    </div>
  );
}
