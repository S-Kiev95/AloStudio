"use client";

import {
  CalendarClock,
  ClipboardList,
  FileText,
  ListChecks,
  Lock,
  GalleryHorizontal,
  MousePointerClick,
  Paperclip,
  ShoppingBag,
  Trash2,
  X,
  Zap,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  WhatsappTemplatePreview,
  renderTemplateText,
} from "@/components/whatsapp/templates-panel";
import {
  type TemplateHeaderFile,
  TemplateHeaderFields,
  headerPreviewProps,
  releaseHeaderFile,
  templateHeaderParams,
  templateHeaderReady,
} from "@/components/whatsapp/template-header-fields";
import { ProductPicker } from "@/components/whatsapp/product-picker";
import { PollPicker } from "@/components/polls/poll-picker";
import {
  type ButtonsDraft,
  ButtonsEditor,
  draftToSend,
  emptyButtonsDraft,
} from "@/components/instagram/quick-replies";
import {
  type CardDraft,
  CardsEditor,
  cardsToSend,
  emptyCard,
} from "@/components/instagram/cards-editor";
import { FormPicker } from "@/components/whatsapp-forms/form-picker";
import { AiSuggestion } from "@/components/conversations/ai-suggestion";
import { AudioAttachment } from "@/components/conversations/message-bubble";
import { type Recording, VoiceRecorder } from "@/components/conversations/voice-recorder";
import {
  ScheduleForm,
  ScheduledMessages,
  defaultScheduleTime,
} from "@/components/conversations/scheduled-messages";
import { SendButton, SendRoom, sendResult } from "@/components/conversations/send-button";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Listbox } from "@/components/ui/listbox";
import { Textarea } from "@/components/ui/textarea";
import { WritingAssist } from "@/components/conversations/writing-assist";
import { useCannedResponses } from "@/lib/api/canned-responses";
import {
  type OutgoingAttachment,
  useConversation,
  useSendMessage,
  useTypingNotice,
} from "@/lib/api/conversations";
import { useScheduleMessage } from "@/lib/api/scheduled-messages";
import { uploadAttachment, uploadVoiceNote } from "@/lib/api/uploads";
import { useWhatsappTemplates } from "@/lib/api/whatsapp-templates";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

type PendingAttachment = OutgoingAttachment & {
  key: string;
  name: string;
  /** Recorded here: to hear it before sending it. */
  recording?: { url: string; seconds: number };
  // Local object URL for an instant image thumbnail (revoked on remove/send).
  previewUrl?: string;
};

// Matches the backend's NUMBER_OF_PERMITTED_ATTACHMENTS cap.
const MAX_ATTACHMENTS = 15;
const MAX_TEXTAREA_HEIGHT_PX = 144; // ~6 lines
// Where a reply's audio reaches the customer; the others send only text.
const AUDIO_CHANNELS = [
  "Channel::Whatsapp",
  "Channel::Instagram",
  "Channel::FacebookPage",
  "Channel::Telegram",
  "Channel::WebWidget",
];
// Shown as a voice note only from Ogg.
const OGG_CHANNELS = ["Channel::Whatsapp", "Channel::Telegram"];
const TEXT_ONLY_CHANNELS = ["Channel::Sms", "Channel::TwilioSms"];

function release(attachment: PendingAttachment) {
  if (attachment.previewUrl) URL.revokeObjectURL(attachment.previewUrl);
  if (attachment.recording) URL.revokeObjectURL(attachment.recording.url);
}

const toSend = ({ external_url, file_type, extension, meta }: PendingAttachment) => ({
  external_url,
  file_type,
  ...(extension ? { extension } : {}),
  ...(meta ? { meta } : {}),
});

const WHATSAPP_24H_NOTICE =
  "Pasaron 24 h desde el último mensaje del contacto. Solo podés mandar una plantilla.";

export function MessageComposer({
  accountId,
  displayId,
  inboxId: inboxIdProp,
  channel: channelProp,
  canReply: canReplyProp,
  initialDraft,
}: {
  accountId: string;
  displayId: number;
  inboxId?: number | null;
  channel?: string | null;
  canReply?: boolean;
  initialDraft?: string;
}) {
  const t = useT();
  const [content, setContent] = useState(initialDraft ?? "");
  const appliedDraftRef = useRef<string | undefined>(initialDraft);

  useEffect(() => {
    if (initialDraft && initialDraft !== appliedDraftRef.current) {
      appliedDraftRef.current = initialDraft;
      setContent(initialDraft);
      requestAnimationFrame(() => textareaRef.current?.focus());
    }
  }, [initialDraft]);
  const [isPrivate, setIsPrivate] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [templateOpen, setTemplateOpen] = useState(false);
  const [productsOpen, setProductsOpen] = useState(false);
  const [pollOpen, setPollOpen] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  // Instagram (F21): buttons under the next message; null = editor closed.
  const [buttons, setButtons] = useState<ButtonsDraft | null>(null);
  const [cards, setCards] = useState<CardDraft[] | null>(null);
  const [selectedTemplateName, setSelectedTemplateName] = useState("");
  const [templateVars, setTemplateVars] = useState<Record<string, string>>({});
  const [templateHeaderFile, setTemplateHeaderFile] = useState<TemplateHeaderFile | null>(null);
  const [templateHeaderVar, setTemplateHeaderVar] = useState("");
  const [attachments, setAttachments] = useState<PendingAttachment[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(false);
  const [micBlocked, setMicBlocked] = useState(false);
  /** The conversation on screen, for a recording that comes back later. */
  const shownRef = useRef(displayId);
  shownRef.current = displayId;
  // The AI suggestion the draft started from (shadow mode): sent along, so
  // the AI learns whether it went out as is or edited.
  const [aiReplyId, setAiReplyId] = useState<number | null>(null);
  // Scheduling (F5): the text, or the template being filled, goes out later.
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [scheduleAt, setScheduleAt] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const keyRef = useRef(0);
  const send = useSendMessage(accountId, displayId);
  const [launch, setLaunch] = useState(0);
  const schedule = useScheduleMessage(accountId, displayId);
  const canned = useCannedResponses(accountId);
  const conv = useConversation(accountId, displayId);
  const typing = useTypingNotice(accountId, displayId);

  useEffect(() => {
    setAiReplyId(null);
  }, [displayId]);

  const channel = channelProp ?? conv.data?.meta?.channel ?? null;
  const inboxId = inboxIdProp ?? conv.data?.inbox_id ?? null;
  const canReply = canReplyProp ?? conv.data?.can_reply ?? true;
  const isWhatsapp = channel === "Channel::Whatsapp";
  const isInstagram = channel === "Channel::Instagram";
  const windowClosed = isWhatsapp && !canReply;
  const textOnly = !isPrivate && TEXT_ONLY_CHANNELS.includes(channel ?? "");
  // WhatsApp free text can only be scheduled before the window closes.
  const textUntil = isWhatsapp ? (conv.data?.schedule_text_until ?? null) : undefined;
  // In its last minutes it can still be sent, no longer scheduled.
  const canScheduleText =
    textUntil === undefined || (textUntil !== null && textUntil * 1000 > Date.now());

  const templatesQ = useWhatsappTemplates(
    accountId,
    inboxId,
    isWhatsapp && templateOpen,
  );
  const approvedTemplates = templatesQ.data?.templates ?? [];
  const selectedTemplate = approvedTemplates.find(
    (tpl) => tpl.name === selectedTemplateName,
  );
  const canSendTemplate =
    Boolean(selectedTemplate) &&
    templateHeaderReady(selectedTemplate, templateHeaderFile, templateHeaderVar) &&
    (selectedTemplate?.variables ?? []).every((n) =>
      Boolean((templateVars[String(n)] ?? "").trim()),
    );

  function resetTemplateHeader() {
    releaseHeaderFile(templateHeaderFile);
    setTemplateHeaderFile(null);
    setTemplateHeaderVar("");
  }

  // One line that grows with the text, like the agent composer.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    if (!content) {
      el.style.height = "";
      el.style.overflowY = "";
      return;
    }
    // Measuring shrinks the box for an instant: with the composer's height
    // held, the messages above don't slide with it.
    const composer = wrapRef.current;
    if (composer) composer.style.minHeight = `${composer.offsetHeight}px`;
    el.style.overflowY = "hidden";
    el.style.height = "auto";
    if (el.scrollHeight > 0) {
      const border = el.offsetHeight - el.clientHeight;
      const fullHeight = el.scrollHeight + border;
      el.style.height = `${Math.min(fullHeight, MAX_TEXTAREA_HEIGHT_PX)}px`;
      // Scroll only once the text is taller than the box can grow.
      el.style.overflowY =
        fullHeight > MAX_TEXTAREA_HEIGHT_PX ? "auto" : "hidden";
    }
    if (composer) composer.style.minHeight = "";
  }, [content]);

  useEffect(() => {
    if (!pickerOpen) return;
    function onDocClick(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setPickerOpen(false);
      }
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setPickerOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKey);
    };
  }, [pickerOpen]);

  // Canned-response quick-insert: while the whole draft is a single
  // "/token", offer the matching responses (Chatwoot's "/" shortcut).
  const slashMatch = /^\/(\S*)$/.exec(content);
  const slashQuery = slashMatch ? slashMatch[1].toLowerCase() : null;
  const allCanned = canned.data ?? [];
  const slashMatches =
    slashQuery !== null
      ? allCanned
          .filter((c) => c.short_code.toLowerCase().includes(slashQuery))
          .slice(0, 6)
      : [];

  const showListbox =
    (slashQuery !== null && slashMatches.length > 0) || pickerOpen;
  const visibleCanned =
    slashQuery !== null ? slashMatches : allCanned.slice(0, 8);

  function insertCanned(text: string) {
    setContent(text);
    setPickerOpen(false);
    // Refocus so the agent keeps editing right after inserting.
    requestAnimationFrame(() => textareaRef.current?.focus());
  }

  async function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const picked = [...(e.target.files ?? [])];
    e.target.value = ""; // let the same files be re-picked after removal
    if (picked.length === 0) return;
    const room = MAX_ATTACHMENTS - attachments.length;
    const files = picked.slice(0, Math.max(0, room));
    if (files.length === 0) return;

    setUploadError(false);
    setUploading(true);
    const results = await Promise.allSettled(
      files.map(async (file): Promise<PendingAttachment> => {
        const up = await uploadAttachment(accountId, file);
        const previewUrl = file.type.startsWith("image/")
          ? URL.createObjectURL(file)
          : undefined;
        return {
          ...up,
          name: file.name,
          key: String(keyRef.current++),
          previewUrl,
        };
      }),
    );
    const ok = results
      .filter(
        (r): r is PromiseFulfilledResult<PendingAttachment> =>
          r.status === "fulfilled",
      )
      .map((r) => r.value);
    if (ok.length > 0) setAttachments((prev) => [...prev, ...ok]);
    if (ok.length < files.length) setUploadError(true);
    setUploading(false);
  }

  async function onRecorded({ blob, seconds }: Recording) {
    setUploadError(false);
    setUploading(true);
    try {
      const up = await uploadVoiceNote(
        accountId,
        blob,
        OGG_CHANNELS.includes(channel ?? "") ? "ogg" : "m4a",
      );
      if (shownRef.current !== displayId) return;
      const note: PendingAttachment = {
        ...up,
        name: t("conversations.composer.voiceNote"),
        key: String(keyRef.current++),
        recording: { url: URL.createObjectURL(blob), seconds },
      };
      setAttachments((prev) => [...prev, note]);
    } catch {
      setUploadError(true);
    } finally {
      setUploading(false);
    }
  }

  function removeAttachment(key: string) {
    setAttachments((prev) => {
      const gone = prev.find((a) => a.key === key);
      if (gone) release(gone);
      return prev.filter((a) => a.key !== key);
    });
  }

  function submit() {
    if (windowClosed && !isPrivate) return;
    const text = content.trim();
    const cardsOut = isInstagram && !isPrivate && cards ? cardsToSend(cards) : [];
    // An incomplete card: the editor says what is missing.
    if (cardsOut === null) return;
    const hasCards = cardsOut.length > 0;
    if ((!text && attachments.length === 0 && !hasCards) || uploading) return;
    const withButtons = isInstagram && !isPrivate && buttons ? draftToSend(buttons) : {};
    const hasButtons = Object.keys(withButtons).length > 0;
    // Instagram shows buttons only with a text.
    if (hasButtons && !text) return;
    // WhatsApp drops the text that goes with an audio: a recording is a
    // message of its own, before the rest.
    const notes = text || hasCards ? attachments.filter((a) => a.recording) : [];
    const files = attachments.filter((a) => !notes.includes(a));
    if (notes.length > 0) send.mutate({ isPrivate, attachments: notes.map(toSend) });
    // The thread shows it right away (and keeps it if it fails), so the box
    // is free for the next message.
    send.mutate({
      content: text || undefined,
      isPrivate,
      aiReplyId: !isPrivate && aiReplyId ? aiReplyId : undefined,
      ...withButtons,
      ...(hasCards ? { instagramCards: cardsOut } : {}),
      attachments: files.length ? files.map(toSend) : undefined,
    });
    setLaunch((n) => n + 1);
    setContent("");
    typing.stop();
    if (hasButtons) setButtons(null);
    if (hasCards) setCards(null);
    if (!isPrivate) setAiReplyId(null);
    setPickerOpen(false);
    attachments.forEach(release);
    setAttachments([]);
    textareaRef.current?.focus();
  }

  function toggleSchedule() {
    if (!scheduleOpen) {
      setScheduleAt(defaultScheduleTime(templateOpen ? undefined : textUntil));
      schedule.reset();
    }
    setScheduleOpen((v) => !v);
  }

  function submitSchedule(scheduledAt: string) {
    const text = content.trim();
    if (!text || attachments.length > 0) return;
    schedule.mutate(
      { content: text, scheduledAt, aiReplyId: aiReplyId ?? undefined },
      {
        onSuccess: () => {
          setContent("");
          setAiReplyId(null);
          setScheduleOpen(false);
        },
      },
    );
  }

  /** Sends the template now, or at ``scheduledAt`` (ISO 8601). */
  function submitTemplate(scheduledAt?: string) {
    if (!selectedTemplate || !canSendTemplate) return;
    const bodyParams: Record<string, string> = {};
    for (const n of selectedTemplate.variables) {
      bodyParams[String(n)] = (templateVars[String(n)] ?? "").trim();
    }
    const renderedContent = renderTemplateText(
      selectedTemplate.body_text ?? selectedTemplate.name,
      bodyParams,
    );
    const header = templateHeaderParams(
      selectedTemplate,
      templateHeaderFile,
      templateHeaderVar,
    );
    const templateParams = {
      name: selectedTemplate.name,
      language: selectedTemplate.language ?? "es",
      processed_params: header ? { header, body: bodyParams } : { body: bodyParams },
    };
    const done = () => {
      setTemplateOpen(false);
      setScheduleOpen(false);
      setSelectedTemplateName("");
      setTemplateVars({});
      resetTemplateHeader();
    };
    if (scheduledAt) {
      schedule.mutate({ content: renderedContent, scheduledAt, templateParams }, { onSuccess: done });
      return;
    }
    send.mutate({ content: renderedContent, isPrivate: false, templateParams });
    done();
  }

  return (
    <div ref={wrapRef} className="relative border-t border-glass bg-surface p-3">
      {showListbox ? (
        <ul
          role="listbox"
          aria-label={t("conversations.composer.cannedResponses")}
          className="absolute bottom-full left-3 right-3 z-20 mb-1 max-h-56 overflow-auto rounded-md border border-glass bg-surface-2 shadow-menu"
        >
          {visibleCanned.length === 0 ? (
            <li className="px-3 py-2 text-xs text-fg-muted">
              {t("conversations.composer.noCanned")}
            </li>
          ) : (
            visibleCanned.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => insertCanned(c.content)}
                  className="flex w-full flex-col items-start gap-0.5 px-3 py-2 text-left hover:bg-hover-glass focus-visible:bg-hover-glass focus-visible:outline-none"
                >
                  <code className="text-xs font-semibold text-lit">
                    /{c.short_code}
                  </code>
                  <span className="w-full truncate text-xs text-fg-muted">
                    {c.content}
                  </span>
                </button>
              </li>
            ))
          )}
        </ul>
      ) : null}

      <ScheduledMessages
        key={`scheduled-${displayId}`}
        accountId={accountId}
        displayId={displayId}
        textUntil={textUntil}
      />

      {!windowClosed ? (
        <AiSuggestion
          key={displayId}
          accountId={accountId}
          displayId={displayId}
          inUseId={aiReplyId}
          onUse={(text, id) => {
            setContent(text);
            setAiReplyId(id);
            setIsPrivate(false);
            requestAnimationFrame(() => textareaRef.current?.focus());
          }}
        />
      ) : null}

      {((isWhatsapp && !windowClosed) || (isInstagram && !isPrivate)) && productsOpen ? (
        <ProductPicker
          channel={isInstagram ? "instagram" : "whatsapp"}
          accountId={accountId}
          displayId={displayId}
          onClose={() => setProductsOpen(false)}
        />
      ) : null}

      {isInstagram && buttons !== null && !isPrivate ? (
        <ButtonsEditor
          draft={buttons}
          onChange={setButtons}
          onClose={() => setButtons(null)}
          text={content}
        />
      ) : null}

      {isInstagram && cards !== null && !isPrivate ? (
        <CardsEditor
          accountId={accountId}
          cards={cards}
          onChange={setCards}
          onClose={() => setCards(null)}
        />
      ) : null}

      {isWhatsapp && pollOpen && !windowClosed ? (
        <PollPicker
          accountId={accountId}
          displayId={displayId}
          onClose={() => setPollOpen(false)}
        />
      ) : null}

      {((isWhatsapp && !windowClosed) || (isInstagram && !isPrivate)) && formOpen ? (
        <FormPicker
          accountId={accountId}
          displayId={displayId}
          channel={isInstagram ? "instagram" : "whatsapp"}
          onClose={() => setFormOpen(false)}
        />
      ) : null}

      {isWhatsapp && templateOpen ? (
        <div
          role="region"
          aria-label="Selector de plantilla de WhatsApp"
          className="mb-3 space-y-3 rounded-lg border border-glass bg-surface-2 p-3"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-fg">
              Enviar plantilla de WhatsApp
            </span>
            <button
              type="button"
              aria-label="Cerrar selector de plantilla"
              onClick={() => setTemplateOpen(false)}
              className="rounded p-1 text-fg-muted hover:bg-hover-glass hover:text-fg"
            >
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>

          {templatesQ.isLoading ? (
            <p className="text-xs text-fg-muted">Cargando plantillas…</p>
          ) : approvedTemplates.length === 0 ? (
            <p className="text-xs text-fg-muted">
              No hay plantillas aprobadas en esta bandeja.
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-2">
                <div className="space-y-1">
                  <Label htmlFor="composer-wa-template">Elegir plantilla</Label>
                  <Listbox
                    id="composer-wa-template"
                    size="sm"
                    className="w-full"
                    value={selectedTemplateName}
                    placeholder="Elegí una plantilla…"
                    onChange={(v) => {
                      setSelectedTemplateName(v);
                      setTemplateVars({});
                      resetTemplateHeader();
                    }}
                    options={approvedTemplates.map((tpl) => ({
                      value: tpl.name,
                      label: `${tpl.name} (${tpl.language ?? "es"})`,
                    }))}
                  />
                </div>

                {selectedTemplate ? (
                  <TemplateHeaderFields
                    accountId={accountId}
                    template={selectedTemplate}
                    idPrefix="composer-wa"
                    file={templateHeaderFile}
                    onFileChange={setTemplateHeaderFile}
                    headerVar={templateHeaderVar}
                    onHeaderVarChange={setTemplateHeaderVar}
                  />
                ) : null}

                {(selectedTemplate?.variables ?? []).map((n) => (
                  <div key={n} className="space-y-1">
                    <Label htmlFor={`composer-wa-var-${n}`}>
                      {`Variable {{${n}}}`}
                    </Label>
                    <Input
                      id={`composer-wa-var-${n}`}
                      value={templateVars[String(n)] ?? ""}
                      onChange={(e) =>
                        setTemplateVars((prev) => ({
                          ...prev,
                          [String(n)]: e.target.value,
                        }))
                      }
                      placeholder={`Valor para {{${n}}}`}
                    />
                  </div>
                ))}

                <p className="text-[11px] text-fg-muted">
                  Meta cobra cada plantilla que entrega.
                </p>

                <div className="flex items-center gap-2 pt-1">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => submitTemplate()}
                    disabled={!canSendTemplate}
                  >
                    Enviar
                  </Button>
                  {!scheduleOpen ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={toggleSchedule}
                      disabled={!canSendTemplate}
                    >
                      <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                      {t("conversations.scheduled.schedule")}
                    </Button>
                  ) : null}
                </div>
                {scheduleOpen ? (
                  <ScheduleForm
                    id="composer-template-schedule-at"
                    value={scheduleAt}
                    onChange={setScheduleAt}
                    confirmLabel={t("conversations.scheduled.schedule")}
                    pending={schedule.isPending}
                    disabled={!canSendTemplate}
                    error={schedule.error}
                    onCancel={() => setScheduleOpen(false)}
                    onConfirm={(iso) => submitTemplate(iso)}
                  />
                ) : null}
              </div>

              {selectedTemplate ? (
                <div className="space-y-1">
                  <p className="text-xs font-medium text-fg-muted">
                    Vista previa
                  </p>
                  <WhatsappTemplatePreview
                    {...headerPreviewProps(
                      selectedTemplate,
                      templateHeaderFile,
                      templateHeaderVar,
                    )}
                    body={selectedTemplate.body_text ?? ""}
                    bodyValues={templateVars}
                  />
                </div>
              ) : null}
            </div>
          )}
        </div>
      ) : null}

      {attachments.length > 0 ? (
        <div className="mb-2 flex flex-wrap gap-2">
          {attachments.map((att) =>
            att.recording ? (
              <div key={att.key} className="flex max-w-full items-center gap-1">
                <AudioAttachment src={att.recording.url} seconds={att.recording.seconds} />
                <button
                  type="button"
                  onClick={() => removeAttachment(att.key)}
                  aria-label={t("conversations.composer.removeAttachment", {
                    name: att.name,
                  })}
                  className="mt-1 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-fg-muted hover:bg-hover-glass hover:text-danger"
                >
                  <Trash2 className="h-4 w-4" aria-hidden />
                </button>
              </div>
            ) : att.previewUrl ? (
              <div
                key={att.key}
                className="group relative h-20 w-20 overflow-hidden rounded-md border border-glass"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={att.previewUrl}
                  alt={att.name}
                  className="h-full w-full object-cover"
                />
                <button
                  type="button"
                  onClick={() => removeAttachment(att.key)}
                  aria-label={t("conversations.composer.removeAttachment", {
                    name: att.name,
                  })}
                  className="absolute right-1 top-1 rounded-full bg-backdrop p-0.5 text-white hover:opacity-90"
                >
                  <X className="h-3.5 w-3.5" aria-hidden />
                </button>
              </div>
            ) : (
              <span
                key={att.key}
                className="flex items-center gap-2 rounded-md border border-glass bg-surface-2 px-2 py-1 text-xs"
              >
                <Paperclip
                  className="h-3 w-3 shrink-0 text-fg-muted"
                  aria-hidden
                />
                <span className="max-w-[12rem] truncate text-fg">
                  {att.name}
                </span>
                <button
                  type="button"
                  onClick={() => removeAttachment(att.key)}
                  aria-label={t("conversations.composer.removeAttachment", {
                    name: att.name,
                  })}
                  className="rounded-sm p-0.5 text-fg-muted hover:text-danger"
                >
                  <X className="h-3 w-3" aria-hidden />
                </button>
              </span>
            ),
          )}
        </div>
      ) : null}

      {scheduleOpen && !templateOpen && !isPrivate && !windowClosed ? (
        <div
          role="region"
          aria-label={t("conversations.scheduled.scheduleMessage")}
          className="mb-3 space-y-2 rounded-lg border border-glass bg-surface-2 p-3"
        >
          {attachments.length > 0 ? (
            <p className="text-xs text-warning">{t("conversations.scheduled.onlyText")}</p>
          ) : null}
          <ScheduleForm
            id="composer-schedule-at"
            value={scheduleAt}
            onChange={setScheduleAt}
            textUntil={textUntil}
            confirmLabel={t("conversations.scheduled.schedule")}
            pending={schedule.isPending}
            disabled={!content.trim() || attachments.length > 0}
            error={schedule.error}
            onCancel={() => setScheduleOpen(false)}
            onConfirm={submitSchedule}
          />
        </div>
      ) : null}

      {windowClosed && !isPrivate ? (
        <p className="mb-2 rounded-md border border-warning bg-surface-2 px-3 py-1.5 text-xs text-warning">
          {WHATSAPP_24H_NOTICE}
        </p>
      ) : null}

      <Textarea
        ref={textareaRef}
        value={content}
        disabled={windowClosed && !isPrivate}
        onChange={(e) => {
          setContent(e.target.value);
          // Emptied: what comes next is not the AI's suggestion any more.
          if (!e.target.value.trim()) setAiReplyId(null);
          if (channel === "Channel::WebWidget" && !isPrivate) typing.key();
        }}
        onKeyDown={(e) => {
          // Enter sends, or takes the first quick reply while they are
          // listed; Shift+Enter is a new line.
          if (
            e.key === "Enter" &&
            !e.shiftKey &&
            !e.nativeEvent.isComposing
          ) {
            e.preventDefault();
            if (showListbox && visibleCanned[0]) {
              insertCanned(visibleCanned[0].content);
            } else {
              submit();
            }
          }
        }}
        rows={1}
        placeholder={
          isPrivate
            ? t("conversations.composer.notePlaceholder")
            : windowClosed
              ? WHATSAPP_24H_NOTICE
              : t("conversations.composer.replyPlaceholder")
        }
        aria-label={
          isPrivate
            ? t("conversations.composer.privateNote")
            : t("conversations.composer.reply")
        }
        className={cn("overflow-y-hidden", isPrivate && "border-warning")}
      />

      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setIsPrivate((v) => !v)}
          aria-pressed={isPrivate}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
            "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
            isPrivate
              ? "border-warning bg-surface-2 text-warning"
              : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
          )}
        >
          <Lock className="h-3.5 w-3.5" aria-hidden />
          {t("conversations.composer.privateNote")}
        </button>

        <button
          type="button"
          onClick={() => setPickerOpen((v) => !v)}
          aria-expanded={showListbox}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
            "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
            pickerOpen
              ? "border-neon bg-focused text-lit"
              : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
          )}
        >
          <Zap className="h-3.5 w-3.5" aria-hidden />
          {t("conversations.composer.quickReplies")}
        </button>

        {isWhatsapp ? (
          <button
            type="button"
            onClick={() => {
              setTemplateOpen((v) => !v);
              setScheduleOpen(false);
            }}
            aria-expanded={templateOpen}
            data-highlighted={windowClosed ? "true" : undefined}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              templateOpen || windowClosed
                ? "border-neon bg-focused font-semibold text-lit ring-1 ring-neon"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <FileText className="h-3.5 w-3.5" aria-hidden />
            Plantilla
          </button>
        ) : null}

        {(isWhatsapp && !windowClosed) || (isInstagram && !isPrivate) ? (
          <button
            type="button"
            onClick={() => {
              setProductsOpen((v) => !v);
              setTemplateOpen(false);
              setPollOpen(false);
              setFormOpen(false);
            }}
            aria-expanded={productsOpen}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              productsOpen
                ? "border-neon bg-focused text-lit"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <ShoppingBag className="h-3.5 w-3.5" aria-hidden />
            Productos
          </button>
        ) : null}

        {isWhatsapp && !windowClosed ? (
          <button
            type="button"
            onClick={() => {
              setPollOpen((v) => !v);
              setProductsOpen(false);
              setTemplateOpen(false);
              setFormOpen(false);
            }}
            aria-expanded={pollOpen}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              pollOpen
                ? "border-neon bg-focused text-lit"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <ListChecks className="h-3.5 w-3.5" aria-hidden />
            {t("polls.composerButton")}
          </button>
        ) : null}

        {(isWhatsapp && !windowClosed) || (isInstagram && !isPrivate) ? (
          <button
            type="button"
            onClick={() => {
              setFormOpen((v) => !v);
              setPollOpen(false);
              setProductsOpen(false);
              setTemplateOpen(false);
            }}
            aria-expanded={formOpen}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              formOpen
                ? "border-neon bg-focused text-lit"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <ClipboardList className="h-3.5 w-3.5" aria-hidden />
            {t("whatsappForms.composerButton")}
          </button>
        ) : null}

        {isInstagram && !isPrivate ? (
          <button
            type="button"
            onClick={() => setButtons((v) => (v === null ? emptyButtonsDraft() : null))}
            aria-expanded={buttons !== null}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              buttons !== null
                ? "border-neon bg-focused text-lit"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <MousePointerClick className="h-3.5 w-3.5" aria-hidden />
            {t("instagram.buttons.composerButton")}
          </button>
        ) : null}
        {isInstagram && !isPrivate ? (
          <button
            type="button"
            onClick={() => setCards((v) => (v === null ? [emptyCard()] : null))}
            aria-pressed={cards !== null}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-control border px-2.5 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              cards !== null
                ? "border-neon bg-focused text-lit"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
            )}
          >
            <GalleryHorizontal className="h-3.5 w-3.5" aria-hidden />
            {t("instagram.cards.composerButton")}
          </button>
        ) : null}

        <WritingAssist
          accountId={accountId}
          displayId={displayId}
          draft={content}
          onDraft={(text, asNote) => {
            setContent(text);
            if (asNote) setIsPrivate(true);
            requestAnimationFrame(() => textareaRef.current?.focus());
          }}
        />

        <input
          ref={fileRef}
          type="file"
          multiple
          onChange={onPickFile}
          className="hidden"
          aria-label={t("conversations.composer.attach")}
          tabIndex={-1}
        />
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => fileRef.current?.click()}
          loading={uploading}
          disabled={uploading || textOnly || attachments.length >= MAX_ATTACHMENTS}
          aria-label={t("conversations.composer.attach")}
          title={textOnly ? t("conversations.composer.textOnly") : undefined}
        >
          <Paperclip className="h-3.5 w-3.5" aria-hidden />
        </Button>

        {!templateOpen ? (
          <SendRoom>
            {!isPrivate && !windowClosed && canScheduleText ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={toggleSchedule}
                aria-expanded={scheduleOpen}
                aria-label={t("conversations.scheduled.scheduleMessage")}
                title={t("conversations.scheduled.scheduleMessage")}
              >
                <CalendarClock className="h-3.5 w-3.5" aria-hidden />
              </Button>
            ) : null}
            {isPrivate || (AUDIO_CHANNELS.includes(channel ?? "") && !windowClosed) ? (
              <VoiceRecorder
                key={displayId}
                labels={{
                  record: t("conversations.composer.record"),
                  stop: t("conversations.composer.stopRecording"),
                  cancel: t("actions.cancel"),
                }}
                disabled={uploading || attachments.length >= MAX_ATTACHMENTS}
                onRecorded={(recording) => void onRecorded(recording)}
                onBlocked={() => setMicBlocked(true)}
                onStart={() => setMicBlocked(false)}
              />
            ) : null}
            <SendButton
              key={`send-${displayId}`}
              launch={launch}
              result={sendResult(send)}
              label={t("actions.send")}
              sentLabel={t("conversations.composer.sentNow")}
              tone={isPrivate ? "warning" : "primary"}
              onClick={submit}
              disabled={
                uploading ||
                (windowClosed && !isPrivate) ||
                (!content.trim() &&
                  attachments.length === 0 &&
                  !(isInstagram && !isPrivate && cards && cardsToSend(cards)?.length))
              }
            />
          </SendRoom>
        ) : null}
      </div>

      {uploadError || micBlocked ? (
        <p role="alert" className="mt-1 text-xs text-danger">
          {uploadError
            ? t("conversations.composer.uploadFailed")
            : t("helpAssistant.problems.microphone")}
        </p>
      ) : null}
    </div>
  );
}
