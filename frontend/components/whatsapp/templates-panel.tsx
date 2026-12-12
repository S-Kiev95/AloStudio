"use client";

import {
  ClipboardList,
  ExternalLink,
  FileText,
  ImageIcon,
  Paperclip,
  Pencil,
  Phone,
  Play,
  Plus,
  RefreshCw,
  Reply,
  Trash2,
  X,
} from "lucide-react";
import { type FormEvent, type ReactNode, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { selectClassName } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { TemplateFormButtonField } from "@/components/whatsapp-forms/template-form-button";
import { ApiError } from "@/lib/api/errors";
import { useIsAccountAdmin } from "@/lib/api/profile";
import {
  type WhatsappTemplateButton,
  type WhatsappTemplateCategory,
  type WhatsappTemplateComponent,
  type WhatsappTemplateFull,
  type WhatsappHeaderFileFormat,
  useAllWhatsappTemplates,
  useCreateWhatsappTemplate,
  useDeleteWhatsappTemplate,
  useEditWhatsappTemplate,
  useSyncWhatsappTemplates,
  useUploadTemplateHeaderSample,
} from "@/lib/api/whatsapp-templates";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey, Translate } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

import {
  HEADER_FILE_ACCEPT,
  HEADER_FILE_HINT_KEYS,
  HEADER_FILE_LABEL_KEYS,
  headerFileFormat,
  isHeaderFileFormat,
} from "./template-header-fields";

const TEMPLATE_NAME_RE = /^[a-z0-9_]{1,512}$/;

export function isValidTemplateName(name: string): boolean {
  return TEMPLATE_NAME_RE.test(name);
}

/** Sorted, distinct `{{n}}` variable numbers found in `text`. */
export function extractTemplateVariables(text: string): number[] {
  const found = new Set<number>();
  for (const m of text.matchAll(/\{\{(\d+)\}\}/g)) {
    const n = Number(m[1]);
    if (Number.isFinite(n) && n > 0) found.add(n);
  }
  return [...found].sort((a, b) => a - b);
}

/** Replace `{{n}}` placeholders with their value (or leave `{{n}}` when blank). */
export function renderTemplateText(
  text: string,
  values: Record<string, string>,
): string {
  return text.replace(/\{\{(\d+)\}\}/g, (full, digits: string) => {
    const val = values[digits]?.trim();
    return val ? val : full;
  });
}

const REJECTED_REASON_KEYS: Record<string, MessageKey> = {
  INVALID_FORMAT: "whatsapp.templates.rejectedReason.INVALID_FORMAT",
  INCORRECT_CATEGORY: "whatsapp.templates.rejectedReason.INCORRECT_CATEGORY",
  ABUSIVE_CONTENT: "whatsapp.templates.rejectedReason.ABUSIVE_CONTENT",
  PROMOTIONAL: "whatsapp.templates.rejectedReason.PROMOTIONAL",
  TAG_CONTENT_MISMATCH: "whatsapp.templates.rejectedReason.TAG_CONTENT_MISMATCH",
  SCAM: "whatsapp.templates.rejectedReason.SCAM",
};

const REJECTED_REASON_ES_FALLBACK: Record<string, string> = {
  INVALID_FORMAT: "Formato inválido",
  INCORRECT_CATEGORY: "Categoría incorrecta",
  ABUSIVE_CONTENT: "Contenido abusivo",
  PROMOTIONAL: "Contenido promocional no permitido en esta categoría",
  TAG_CONTENT_MISMATCH: "El contenido no coincide con la categoría",
  SCAM: "Posible estafa o engaño",
};

export function translateRejectedReason(
  reason: string | null | undefined,
  t?: Translate,
): string | null {
  if (!reason || reason === "NONE") return null;
  const key = REJECTED_REASON_KEYS[reason];
  if (key && t) return t(key);
  return REJECTED_REASON_ES_FALLBACK[reason] ?? reason;
}

const STATUS_META: Record<string, { labelKey: MessageKey; className: string }> = {
  APPROVED: {
    labelKey: "whatsapp.templates.status.APPROVED",
    className: "border border-success bg-surface-2 text-success",
  },
  PENDING: {
    labelKey: "whatsapp.templates.status.PENDING",
    className: "border border-warning bg-surface-2 text-warning",
  },
  IN_APPEAL: {
    labelKey: "whatsapp.templates.status.PENDING",
    className: "border border-warning bg-surface-2 text-warning",
  },
  PENDING_DELETION: {
    labelKey: "whatsapp.templates.status.PENDING",
    className: "border border-warning bg-surface-2 text-warning",
  },
  REJECTED: {
    labelKey: "whatsapp.templates.status.REJECTED",
    className: "border border-danger bg-surface-2 text-danger",
  },
  PAUSED: {
    labelKey: "whatsapp.templates.status.PAUSED",
    className: "border border-warning bg-surface-2 text-warning",
  },
  DISABLED: {
    labelKey: "whatsapp.templates.status.DISABLED",
    className: "border border-glass bg-surface-2 text-fg-muted",
  },
};

const CATEGORY_OPTIONS: Array<{
  value: WhatsappTemplateCategory;
  labelKey: MessageKey;
  descKey: MessageKey;
}> = [
  {
    value: "UTILITY",
    labelKey: "whatsapp.templates.category.UTILITY",
    descKey: "whatsapp.templates.category.UTILITY_DESC",
  },
  {
    value: "MARKETING",
    labelKey: "whatsapp.templates.category.MARKETING",
    descKey: "whatsapp.templates.category.MARKETING_DESC",
  },
  {
    value: "AUTHENTICATION",
    labelKey: "whatsapp.templates.category.AUTHENTICATION",
    descKey: "whatsapp.templates.category.AUTHENTICATION_DESC",
  },
];

const LANGUAGE_OPTIONS: Array<{ value: string; labelKey: MessageKey }> = [
  { value: "es", labelKey: "whatsapp.templates.languages.es" },
  { value: "es_AR", labelKey: "whatsapp.templates.languages.es_AR" },
  { value: "es_MX", labelKey: "whatsapp.templates.languages.es_MX" },
  { value: "en_US", labelKey: "whatsapp.templates.languages.en_US" },
  { value: "pt_BR", labelKey: "whatsapp.templates.languages.pt_BR" },
];

function categoryLabel(cat: string | null | undefined, t: Translate): string {
  if (!cat) return "";
  const upper = cat.toUpperCase();
  const opt = CATEGORY_OPTIONS.find((c) => c.value === upper);
  return opt ? t(opt.labelKey) : cat;
}

export type DraftButton = {
  type: "QUICK_REPLY" | "URL" | "PHONE_NUMBER" | "FLOW";
  text: string;
  url: string;
  urlExample: string;
  phoneNumber: string;
  /** A FLOW button: the account's form it opens… */
  formId?: number | null;
  /** …or, editing a template, the button as Meta keeps it (its Flow). */
  flow?: WhatsappTemplateButton;
};

export type TemplateHeaderFormat = "TEXT" | WhatsappHeaderFileFormat;

const HEADER_FORMATS: TemplateHeaderFormat[] = ["TEXT", "IMAGE", "VIDEO", "DOCUMENT"];

const HEADER_TYPE_KEYS: Record<TemplateHeaderFormat, MessageKey> = {
  TEXT: "whatsapp.templates.headerType.TEXT",
  IMAGE: "whatsapp.templates.headerType.IMAGE",
  VIDEO: "whatsapp.templates.headerType.VIDEO",
  DOCUMENT: "whatsapp.templates.headerType.DOCUMENT",
};

export type TemplateEditorDraft = {
  /** TEXT unless the header carries an image, video or document. */
  headerFormat?: TemplateHeaderFormat;
  /** Meta's handle of the header file's sample (file headers only). */
  headerHandle?: string;
  headerText: string;
  headerExample: string;
  bodyText: string;
  bodyExamples: Record<string, string>;
  footerText: string;
  buttons: DraftButton[];
};

/** Build Meta's `components` array from the editor fields. */
export function buildTemplateComponents(
  draft: TemplateEditorDraft,
): WhatsappTemplateComponent[] {
  const components: WhatsappTemplateComponent[] = [];

  const header = draft.headerText.trim();
  const fileFormat =
    draft.headerFormat && draft.headerFormat !== "TEXT" ? draft.headerFormat : null;
  if (fileFormat) {
    if (draft.headerHandle) {
      components.push({
        type: "HEADER",
        format: fileFormat,
        example: { header_handle: [draft.headerHandle] },
      });
    }
  } else if (header) {
    const headerVars = extractTemplateVariables(header);
    const headerEx = draft.headerExample.trim();
    components.push(
      headerVars.length > 0 && headerEx
        ? {
            type: "HEADER",
            format: "TEXT",
            text: header,
            example: { header_text: [headerEx] },
          }
        : {
            type: "HEADER",
            format: "TEXT",
            text: header,
          },
    );
  }

  const body = draft.bodyText.trim();
  const bodyVars = extractTemplateVariables(body);
  if (bodyVars.length > 0) {
    components.push({
      type: "BODY",
      text: body,
      example: {
        body_text: [
          bodyVars.map((n) => (draft.bodyExamples[String(n)] ?? "").trim()),
        ],
      },
    });
  } else {
    components.push({
      type: "BODY",
      text: body,
    });
  }

  const footer = draft.footerText.trim();
  if (footer) {
    components.push({
      type: "FOOTER",
      text: footer,
    });
  }

  const builtButtons: WhatsappTemplateButton[] = [];
  for (const b of draft.buttons) {
    const text = b.text.trim();
    if (!text) continue;
    if (b.type === "QUICK_REPLY") {
      builtButtons.push({ type: "QUICK_REPLY", text });
    } else if (b.type === "URL") {
      const url = b.url.trim();
      const ex = b.urlExample.trim();
      builtButtons.push(
        url.includes("{{1}}") && ex
          ? { type: "URL", text, url, example: [ex] }
          : { type: "URL", text, url },
      );
    } else if (b.type === "PHONE_NUMBER") {
      builtButtons.push({
        type: "PHONE_NUMBER",
        text,
        phone_number: b.phoneNumber.trim(),
      });
    } else if (b.type === "FLOW") {
      if (b.formId != null) {
        builtButtons.push({ type: "FLOW", text, form_id: b.formId });
      } else if (b.flow?.type === "FLOW") {
        builtButtons.push({ ...b.flow, text });
      }
    }
  }
  if (builtButtons.length > 0) {
    components.push({
      type: "BUTTONS",
      buttons: builtButtons,
    });
  }

  return components;
}

function parseTemplateComponents(tpl: WhatsappTemplateFull): TemplateEditorDraft {
  const draft: TemplateEditorDraft = {
    headerText: "",
    headerExample: "",
    bodyText: tpl.body_text ?? "",
    bodyExamples: {},
    footerText: "",
    buttons: [],
  };

  for (const comp of tpl.components ?? []) {
    const headerFile =
      comp.type === "HEADER" && isHeaderFileFormat(comp.format)
        ? (comp.format?.toUpperCase() as WhatsappHeaderFileFormat)
        : null;
    if (comp.type === "HEADER" && headerFile) {
      // Synced templates carry Meta's URL to the sample in place of the handle.
      draft.headerFormat = headerFile;
      draft.headerHandle = comp.example?.header_handle?.[0] ?? "";
    } else if (comp.type === "HEADER" && typeof comp.text === "string") {
      draft.headerText = comp.text;
      const ex = comp.example?.header_text?.[0];
      if (typeof ex === "string") draft.headerExample = ex;
    } else if (comp.type === "BODY" && typeof comp.text === "string") {
      draft.bodyText = comp.text;
      const vars = extractTemplateVariables(comp.text);
      const exRow = comp.example?.body_text?.[0] ?? [];
      vars.forEach((n, idx) => {
        if (typeof exRow[idx] === "string") {
          draft.bodyExamples[String(n)] = exRow[idx];
        }
      });
    } else if (comp.type === "FOOTER" && typeof comp.text === "string") {
      draft.footerText = comp.text;
    } else if (comp.type === "BUTTONS" && Array.isArray(comp.buttons)) {
      draft.buttons = comp.buttons.map((b) => {
        if (b.type === "URL") {
          return {
            type: "URL",
            text: b.text ?? "",
            url: b.url ?? "",
            urlExample: Array.isArray(b.example) ? (b.example[0] ?? "") : "",
            phoneNumber: "",
          };
        }
        if (b.type === "PHONE_NUMBER") {
          return {
            type: "PHONE_NUMBER",
            text: b.text ?? "",
            url: "",
            urlExample: "",
            phoneNumber: b.phone_number ?? "",
          };
        }
        if (b.type === "FLOW") {
          return {
            type: "FLOW",
            text: b.text ?? "",
            url: "",
            urlExample: "",
            phoneNumber: "",
            formId: null,
            flow: b,
          };
        }
        return {
          type: "QUICK_REPLY",
          text: b.text ?? "",
          url: "",
          urlExample: "",
          phoneNumber: "",
        };
      });
    }
  }

  return draft;
}

/** How the contact sees the template in WhatsApp: a received bubble with the
 *  buttons attached under it. `framed` puts it in a chat (top bar with the
 *  business name and the wallpaper) for the editor; the composer shows the
 *  bubble alone. Colors are WhatsApp's own, light and dark. */
export function WhatsappTemplatePreview({
  header,
  headerValues,
  headerMedia,
  body,
  bodyValues,
  footer,
  buttons,
  businessName,
  framed = false,
}: {
  header?: string | null;
  headerValues?: Record<string, string>;
  /** A file header in place of the text one: the picked image is shown,
   *  a video or an image not picked yet as a placeholder, a document as
   *  its name. */
  headerMedia?: {
    format: WhatsappHeaderFileFormat;
    url?: string | null;
    name?: string | null;
  };
  body: string;
  bodyValues?: Record<string, string>;
  footer?: string | null;
  buttons?: Array<{
    type: string;
    text: string;
    url?: string;
    phone_number?: string;
  }>;
  businessName?: string;
  framed?: boolean;
}) {
  const t = useT();
  const renderedHeader =
    !headerMedia && header?.trim()
      ? renderTemplateText(header.trim(), headerValues ?? {})
      : null;
  const renderedBody = renderTemplateText(body, bodyValues ?? {});
  const trimmedFooter = footer?.trim() || null;
  const visibleButtons = (buttons ?? []).filter((b) => b.text.trim().length > 0);
  // Meta's link to a synced sample expires: fall back to the placeholder.
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null);

  let media: ReactNode = null;
  if (headerMedia?.format === "DOCUMENT") {
    media = (
      <div className="flex items-center gap-2 rounded-md bg-[#f0f2f5] px-2.5 py-2 dark:bg-[#1d282f]">
        <FileText className="h-6 w-6 shrink-0 text-[#e2574c]" aria-hidden />
        <span className="min-w-0 truncate text-[13px] leading-5">
          {headerMedia.name || t("whatsapp.templates.headerType.DOCUMENT")}
        </span>
      </div>
    );
  } else if (
    headerMedia?.format === "IMAGE" &&
    headerMedia.url &&
    headerMedia.url !== brokenUrl
  ) {
    const url = headerMedia.url;
    media = (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={url}
        alt={headerMedia.name || t(HEADER_TYPE_KEYS.IMAGE)}
        onError={() => setBrokenUrl(url)}
        className="aspect-[1.91/1] w-full rounded-md object-cover"
      />
    );
  } else if (headerMedia) {
    media = (
      <div
        role="img"
        aria-label={t(HEADER_TYPE_KEYS[headerMedia.format])}
        className="flex aspect-[1.91/1] w-full items-center justify-center rounded-md bg-[#dfe5e7] text-[#54656f] dark:bg-[#374248] dark:text-[#aebac1]"
      >
        {headerMedia.format === "VIDEO" ? (
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-black/40 text-white">
            <Play className="h-5 w-5 fill-current" aria-hidden />
          </span>
        ) : (
          <ImageIcon className="h-8 w-8" aria-hidden />
        )}
      </div>
    );
  }

  const bubble = (
    <div className="relative w-full max-w-[300px] rounded-lg rounded-tl-none bg-white text-[#111b21] shadow-[0_1px_0.5px_rgba(11,20,26,0.13)] dark:bg-[#202c33] dark:text-[#e9edef]">
      <span
        aria-hidden
        className="absolute -left-2 top-0 h-0 w-0 border-l-[8px] border-t-[8px] border-l-transparent border-t-white dark:border-t-[#202c33]"
      />
      {media ? <div className="px-1 pt-1">{media}</div> : null}
      <div className="px-2.5 pb-1.5 pt-2">
        {renderedHeader ? (
          <p className="mb-1 text-[15px] font-bold leading-5">{renderedHeader}</p>
        ) : null}
        <p
          className={cn(
            "whitespace-pre-wrap break-words text-[14px] leading-[19px]",
            !renderedBody && "italic text-[#667781] dark:text-[#8696a0]",
          )}
        >
          {renderedBody || t("whatsapp.templates.previewBodyPlaceholder")}
        </p>
        {trimmedFooter ? (
          <p className="mt-1 text-[13px] leading-[17px] text-[#667781] dark:text-[#8696a0]">
            {trimmedFooter}
          </p>
        ) : null}
        <p className="mt-0.5 text-right text-[11px] leading-none text-[#667781] dark:text-[#8696a0]">
          10:24
        </p>
      </div>
      {visibleButtons.map((btn, idx) => (
        <div
          key={idx}
          className="flex items-center justify-center gap-1.5 border-t border-[#e9edef] px-3 py-2 text-[14px] font-medium text-[#027eb5] dark:border-[#2a3942] dark:text-[#53bdeb]"
        >
          {btn.type === "URL" ? (
            <ExternalLink className="h-4 w-4 shrink-0" aria-hidden />
          ) : btn.type === "PHONE_NUMBER" ? (
            <Phone className="h-4 w-4 shrink-0" aria-hidden />
          ) : btn.type === "FLOW" ? (
            <ClipboardList className="h-4 w-4 shrink-0" aria-hidden />
          ) : (
            <Reply className="h-4 w-4 shrink-0" aria-hidden />
          )}
          <span className="truncate">{btn.text}</span>
        </div>
      ))}
    </div>
  );

  if (!framed) {
    return <div data-testid="whatsapp-template-preview">{bubble}</div>;
  }

  const name = businessName?.trim() || t("whatsapp.templates.previewBusinessFallback");
  return (
    <div
      data-testid="whatsapp-template-preview"
      className="overflow-hidden rounded-md border border-glass"
    >
      <div className="flex items-center gap-2.5 bg-[#008069] px-3 py-2.5 text-white dark:bg-[#202c33] dark:text-[#e9edef]">
        <span
          aria-hidden
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#dfe5e7] text-sm font-semibold text-[#54656f]"
        >
          {name.charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0">
          <p className="truncate text-[15px] font-medium leading-5">{name}</p>
          <p className="text-[12px] leading-4 text-[#d9fdd3] dark:text-[#8696a0]">
            {t("whatsapp.profile.businessAccount")}
          </p>
        </div>
      </div>
      <div className="flex min-h-[360px] flex-col items-start bg-[#efeae2] px-4 py-4 dark:bg-[#0b141a]">
        <span className="mb-3 self-center rounded-md border border-black/10 bg-white px-2.5 py-1 text-[11px] font-medium uppercase text-[#54656f] dark:border-white/10 dark:bg-[#182229] dark:text-[#8696a0]">
          {t("whatsapp.templates.previewToday")}
        </span>
        {bubble}
      </div>
    </div>
  );
}

export function WhatsappTemplatesPanel({
  accountId,
  inboxId,
  inboxName,
}: {
  accountId: string;
  inboxId: number;
  /** Shown as the business name in the preview's chat bar. */
  inboxName?: string;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  const confirm = useConfirm();
  const isAdmin = useIsAccountAdmin(accountId);
  const templatesQ = useAllWhatsappTemplates(accountId, inboxId);
  const syncMutation = useSyncWhatsappTemplates(accountId, inboxId);
  const createMutation = useCreateWhatsappTemplate(accountId, inboxId);
  const editMutation = useEditWhatsappTemplate(accountId, inboxId);
  const deleteMutation = useDeleteWhatsappTemplate(accountId, inboxId);
  const sampleMutation = useUploadTemplateHeaderSample(accountId, inboxId);
  const sampleRef = useRef<HTMLInputElement>(null);

  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<WhatsappTemplateFull | null>(null);
  const [name, setName] = useState("");
  const [category, setCategory] = useState<WhatsappTemplateCategory>("UTILITY");
  const [language, setLanguage] = useState("es");
  const [headerFormat, setHeaderFormat] = useState<TemplateHeaderFormat>("TEXT");
  // The file header's sample: Meta's handle, plus a local preview of an image.
  const [headerSample, setHeaderSample] = useState<{
    handle: string;
    name: string | null;
    previewUrl: string | null;
  } | null>(null);
  const [sampleError, setSampleError] = useState<string | null>(null);
  const [headerText, setHeaderText] = useState("");
  const [headerExample, setHeaderExample] = useState("");
  const [bodyText, setBodyText] = useState("");
  const [bodyExamples, setBodyExamples] = useState<Record<string, string>>({});
  const [footerText, setFooterText] = useState("");
  const [buttons, setButtons] = useState<DraftButton[]>([]);
  const [editorError, setEditorError] = useState<string | null>(null);
  const [panelError, setPanelError] = useState<string | null>(null);
  const [reviewNotice, setReviewNotice] = useState<string | null>(null);

  const templates = templatesQ.data?.templates ?? [];
  const lastUpdated = templatesQ.data?.last_updated ?? null;

  function replaceHeaderSample(next: typeof headerSample) {
    if (headerSample?.previewUrl?.startsWith("blob:")) {
      URL.revokeObjectURL(headerSample.previewUrl);
    }
    setHeaderSample(next);
    setSampleError(null);
  }

  function chooseHeaderFormat(format: TemplateHeaderFormat) {
    if (format === headerFormat) return;
    setHeaderFormat(format);
    replaceHeaderSample(null);
  }

  async function pickHeaderSample(file: File | undefined) {
    if (!file || headerFormat === "TEXT") return;
    setSampleError(null);
    try {
      const handle = await sampleMutation.mutateAsync({ file, format: headerFormat });
      replaceHeaderSample({
        handle,
        name: file.name,
        previewUrl: headerFormat === "IMAGE" ? URL.createObjectURL(file) : null,
      });
    } catch (err) {
      setSampleError(
        err instanceof ApiError ? err.message : t("whatsapp.templates.headerFile.error"),
      );
    }
  }

  function openCreate() {
    setEditing(null);
    setName("");
    setCategory("UTILITY");
    setLanguage("es");
    setHeaderFormat("TEXT");
    replaceHeaderSample(null);
    setHeaderText("");
    setHeaderExample("");
    setBodyText("");
    setBodyExamples({});
    setFooterText("");
    setButtons([]);
    setEditorError(null);
    setReviewNotice(null);
    setEditorOpen(true);
  }

  function openEdit(tpl: WhatsappTemplateFull) {
    const parsed = parseTemplateComponents(tpl);
    setEditing(tpl);
    setName(tpl.name);
    setCategory(
      (tpl.category?.toUpperCase() as WhatsappTemplateCategory) || "UTILITY",
    );
    setLanguage(tpl.language || "es");
    setHeaderFormat(parsed.headerFormat ?? "TEXT");
    replaceHeaderSample(
      parsed.headerHandle
        ? {
            handle: parsed.headerHandle,
            name: null,
            previewUrl: parsed.headerFormat === "IMAGE" ? parsed.headerHandle : null,
          }
        : null,
    );
    setHeaderText(parsed.headerText);
    setHeaderExample(parsed.headerExample);
    setBodyText(parsed.bodyText);
    setBodyExamples(parsed.bodyExamples);
    setFooterText(parsed.footerText);
    setButtons(parsed.buttons);
    setEditorError(null);
    setReviewNotice(null);
    setEditorOpen(true);
  }

  function closeEditor() {
    setEditorOpen(false);
    setEditing(null);
    setEditorError(null);
    replaceHeaderSample(null);
  }

  function addBodyVariable() {
    const existing = extractTemplateVariables(bodyText);
    const nextNum = existing.length > 0 ? Math.max(...existing) + 1 : 1;
    const spacer =
      bodyText.length > 0 && !/\s$/.test(bodyText) ? " " : "";
    setBodyText(`${bodyText}${spacer}{{${nextNum}}}`);
  }

  const quickReplyCount = buttons.filter((b) => b.type === "QUICK_REPLY").length;
  const actionButtonCount = buttons.filter(
    (b) => b.type === "URL" || b.type === "PHONE_NUMBER",
  ).length;
  // One button that opens a form (F20) per template.
  const flowButtonCount = buttons.filter((b) => b.type === "FLOW").length;

  function addButton(type: DraftButton["type"]) {
    if (type === "QUICK_REPLY" && quickReplyCount >= 3) return;
    if (type === "FLOW" && flowButtonCount >= 1) return;
    if ((type === "URL" || type === "PHONE_NUMBER") && actionButtonCount >= 2) return;
    setButtons((prev) => [
      ...prev,
      { type, text: "", url: "", urlExample: "", phoneNumber: "" },
    ]);
  }

  function updateButton(idx: number, patch: Partial<DraftButton>) {
    setButtons((prev) =>
      prev.map((b, i) => (i === idx ? { ...b, ...patch } : b)),
    );
  }

  function removeButton(idx: number) {
    setButtons((prev) => prev.filter((_, i) => i !== idx));
  }

  const nameTouchedInvalid =
    !editing && name.length > 0 && !isValidTemplateName(name);
  const bodyVars = extractTemplateVariables(bodyText);
  const headerVars = extractTemplateVariables(headerText);
  const isSaving = createMutation.isPending || editMutation.isPending;

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setEditorError(null);

    if (!editing) {
      const trimmedName = name.trim();
      if (!trimmedName || !isValidTemplateName(trimmedName)) {
        setEditorError(t("whatsapp.templates.nameInvalidError"));
        return;
      }
    }

    if (!bodyText.trim()) {
      setEditorError(t("whatsapp.templates.errBodyRequired"));
      return;
    }

    if (headerFormat !== "TEXT" && !headerSample?.handle) {
      setEditorError(t("whatsapp.templates.errHeaderSampleRequired"));
      return;
    }

    if (headerFormat === "TEXT" && headerVars.length > 0 && !headerExample.trim()) {
      setEditorError(t("whatsapp.templates.errHeaderExampleRequired"));
      return;
    }

    const missingBodyExample = bodyVars.some(
      (n) => !(bodyExamples[String(n)] ?? "").trim(),
    );
    if (missingBodyExample) {
      setEditorError(t("whatsapp.templates.errBodyExampleRequired"));
      return;
    }

    for (const b of buttons) {
      if (!b.text.trim()) {
        setEditorError(t("whatsapp.templates.errButtonTextRequired"));
        return;
      }
      if (b.type === "URL" && !b.url.trim()) {
        setEditorError(t("whatsapp.templates.errButtonUrlRequired"));
        return;
      }
      if (b.type === "URL" && b.url.includes("{{1}}") && !b.urlExample.trim()) {
        setEditorError(t("whatsapp.templates.errButtonUrlExampleRequired"));
        return;
      }
      if (b.type === "PHONE_NUMBER" && !b.phoneNumber.trim()) {
        setEditorError(t("whatsapp.templates.errButtonPhoneRequired"));
        return;
      }
      if (b.type === "FLOW" && b.formId == null && !b.flow) {
        setEditorError(t("whatsapp.templates.errButtonFormRequired"));
        return;
      }
    }

    const components = buildTemplateComponents({
      headerFormat,
      headerHandle: headerSample?.handle,
      headerText,
      headerExample,
      bodyText,
      bodyExamples,
      footerText,
      buttons,
    });

    try {
      if (editing && editing.id) {
        await editMutation.mutateAsync({
          id: String(editing.id),
          category,
          components,
        });
      } else {
        await createMutation.mutateAsync({
          name: name.trim(),
          category,
          language,
          components,
        });
      }
      closeEditor();
      setReviewNotice(t("whatsapp.templates.reviewNotice"));
    } catch (err) {
      setEditorError(
        err instanceof ApiError
          ? err.message
          : (err as { message?: string })?.message ??
              t("whatsapp.templates.saveError"),
      );
    }
  }

  async function handleDelete(tpl: WhatsappTemplateFull) {
    if (
      !(await confirm(t("whatsapp.templates.deleteConfirm", { name: tpl.name })))
    ) {
      return;
    }
    setPanelError(null);
    try {
      await deleteMutation.mutateAsync(String(tpl.id ?? tpl.name));
    } catch (err) {
      setPanelError(
        err instanceof ApiError
          ? err.message
          : (err as { message?: string })?.message ??
              t("whatsapp.templates.deleteError"),
      );
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            loading={syncMutation.isPending}
            onClick={() => syncMutation.mutate()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden />
            {t("whatsapp.templates.syncButton")}
          </Button>
          {lastUpdated ? (
            <span className="text-xs text-fg-muted">
              {t("whatsapp.templates.lastUpdated", {
                date: new Date(lastUpdated * 1000).toLocaleString(intlTag),
              })}
            </span>
          ) : null}
        </div>
        {isAdmin && !editorOpen ? (
          <Button type="button" size="sm" onClick={openCreate}>
            <Plus className="h-4 w-4" aria-hidden />
            {t("whatsapp.templates.newTemplate")}
          </Button>
        ) : null}
      </div>

      {reviewNotice ? (
        <p
          role="status"
          className="rounded-md border border-glass bg-surface-2 px-3 py-2 text-xs text-fg-muted"
        >
          {reviewNotice}
        </p>
      ) : null}

      {panelError ? (
        <p role="alert" className="text-sm text-danger">
          {panelError}
        </p>
      ) : null}

      {editorOpen && isAdmin ? (
        <div
          role="dialog"
          aria-label={
            editing
              ? t("whatsapp.templates.editorEditTitle")
              : t("whatsapp.templates.editorCreateTitle")
          }
          className="rounded-xl border border-glass bg-surface-2 p-5 sm:p-6"
        >
          <div className="mb-5 flex items-center justify-between border-b border-glass pb-3">
            <h3 className="text-sm font-semibold text-fg">
              {editing
                ? t("whatsapp.templates.editorEditHeading", { name: editing.name })
                : t("whatsapp.templates.editorCreateTitle")}
            </h3>
            <button
              type="button"
              aria-label={t("whatsapp.templates.closeEditorAria")}
              onClick={closeEditor}
              className="relative rounded-md p-1 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:bg-hover-glass hover:text-fg"
            >
              <X className="h-4 w-4" aria-hidden />
            </button>
          </div>

          <form
            onSubmit={(e) => void handleSave(e)}
            className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]"
          >
            <div className="space-y-5">
              {editorError ? (
                <p role="alert" className="text-sm text-danger">
                  {editorError}
                </p>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
                <div className="space-y-1">
                  <Label htmlFor="wa-tpl-name">{t("whatsapp.templates.nameLabel")}</Label>
                  <Input
                    id="wa-tpl-name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    disabled={Boolean(editing)}
                    placeholder={t("whatsapp.templates.namePlaceholder")}
                    aria-invalid={nameTouchedInvalid}
                  />
                  {nameTouchedInvalid ? (
                    <p role="alert" className="text-xs text-danger">
                      {t("whatsapp.templates.nameInvalidHint")}
                    </p>
                  ) : (
                    <p className="text-[11px] text-fg-muted">
                      {t("whatsapp.templates.nameHint")}
                    </p>
                  )}
                </div>

                <div className="space-y-1">
                  <Label htmlFor="wa-tpl-language">
                    {t("whatsapp.templates.languageLabel")}
                  </Label>
                  <select
                    id="wa-tpl-language"
                    className={selectClassName()}
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    disabled={Boolean(editing)}
                  >
                    {LANGUAGE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {t(opt.labelKey)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <fieldset className="space-y-1.5">
                <legend className="mb-1.5 text-sm font-medium text-fg">
                  {t("whatsapp.templates.categoryLegend")}
                </legend>
                <div className="grid gap-2 sm:grid-cols-3">
                  {CATEGORY_OPTIONS.map((opt) => (
                    <label
                      key={opt.value}
                      className={cn(
                        "flex cursor-pointer flex-col gap-1 rounded-lg border px-3 py-2.5 transition-colors",
                        category === opt.value
                          ? "border-neon bg-focused"
                          : "border-glass bg-surface hover:bg-hover-glass",
                      )}
                    >
                      <span className="flex items-center gap-2 text-sm font-medium text-fg">
                        <input
                          type="radio"
                          name="wa-tpl-category"
                          value={opt.value}
                          checked={category === opt.value}
                          onChange={() => setCategory(opt.value)}
                          className="accent-[currentColor]"
                        />
                        {t(opt.labelKey)}
                      </span>
                      <span className="text-xs leading-snug text-fg-muted">
                        {t(opt.descKey)}
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>

              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Label
                    htmlFor={headerFormat === "TEXT" ? "wa-tpl-header" : "wa-tpl-header-sample"}
                  >
                    {t("whatsapp.templates.headerLabel")}
                  </Label>
                  <div
                    role="radiogroup"
                    aria-label={t("whatsapp.templates.headerTypeLabel")}
                    className="flex flex-wrap gap-1.5"
                  >
                    {HEADER_FORMATS.map((format) => {
                      const chosen = headerFormat === format;
                      return (
                        <button
                          key={format}
                          type="button"
                          role="radio"
                          aria-checked={chosen}
                          disabled={sampleMutation.isPending}
                          onClick={() => chooseHeaderFormat(format)}
                          className={cn(
                            "rounded-control border px-2.5 py-1 text-xs transition-colors disabled:opacity-60",
                            chosen
                              ? "border-neon bg-neon/10 text-fg"
                              : "border-glass text-fg-muted hover:bg-hover-glass hover:text-fg",
                          )}
                        >
                          {t(HEADER_TYPE_KEYS[format])}
                        </button>
                      );
                    })}
                  </div>
                </div>
                {headerFormat === "TEXT" ? (
                  <>
                    <Input
                      id="wa-tpl-header"
                      value={headerText}
                      onChange={(e) => setHeaderText(e.target.value)}
                      placeholder={t("whatsapp.templates.headerPlaceholder")}
                    />
                    {headerVars.length > 0 ? (
                      <div className="space-y-1 pt-1">
                        <Label htmlFor="wa-tpl-header-example">
                          {t("whatsapp.templates.headerExampleLabel")}
                        </Label>
                        <Input
                          id="wa-tpl-header-example"
                          value={headerExample}
                          onChange={(e) => setHeaderExample(e.target.value)}
                          placeholder={t("whatsapp.templates.headerExamplePlaceholder")}
                        />
                      </div>
                    ) : null}
                  </>
                ) : (
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        loading={sampleMutation.isPending}
                        onClick={() => sampleRef.current?.click()}
                      >
                        <Paperclip className="h-3.5 w-3.5" aria-hidden />
                        {headerSample
                          ? t("whatsapp.templates.headerSampleChange")
                          : t("whatsapp.templates.headerSamplePick")}
                      </Button>
                      <span className="min-w-0 truncate text-xs text-fg-muted">
                        {headerSample?.name ?? t(HEADER_FILE_HINT_KEYS[headerFormat])}
                      </span>
                    </div>
                    <input
                      ref={sampleRef}
                      id="wa-tpl-header-sample"
                      type="file"
                      accept={HEADER_FILE_ACCEPT[headerFormat]}
                      className="hidden"
                      aria-label={t(HEADER_FILE_LABEL_KEYS[headerFormat])}
                      onChange={(e) => {
                        const picked = e.target.files?.[0];
                        e.target.value = "";
                        void pickHeaderSample(picked);
                      }}
                    />
                    {sampleError ? (
                      <p role="alert" className="text-xs text-danger">
                        {sampleError}
                      </p>
                    ) : null}
                    <p className="text-[11px] text-fg-muted">
                      {t("whatsapp.templates.headerSampleNote")}
                    </p>
                  </div>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="wa-tpl-body">{t("whatsapp.templates.bodyLabel")}</Label>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={addBodyVariable}
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden />
                    {t("whatsapp.templates.addVariable")}
                  </Button>
                </div>
                <Textarea
                  id="wa-tpl-body"
                  rows={6}
                  value={bodyText}
                  onChange={(e) => setBodyText(e.target.value)}
                  placeholder={t("whatsapp.templates.bodyPlaceholder")}
                />
                {bodyVars.length > 0 ? (
                  <div className="space-y-2 rounded-md border border-glass bg-surface p-2.5">
                    <p className="text-xs font-medium text-fg">
                      {t("whatsapp.templates.bodyExamplesHeading")}
                    </p>
                    {bodyVars.map((n) => (
                      <div key={n} className="space-y-1">
                        <Label htmlFor={`wa-tpl-var-${n}`}>
                          {t("whatsapp.templates.bodyExampleLabel", { n })}
                        </Label>
                        <Input
                          id={`wa-tpl-var-${n}`}
                          value={bodyExamples[String(n)] ?? ""}
                          onChange={(e) =>
                            setBodyExamples((prev) => ({
                              ...prev,
                              [String(n)]: e.target.value,
                            }))
                          }
                          placeholder={t("whatsapp.templates.bodyExamplePlaceholder", { n })}
                        />
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="wa-tpl-footer">{t("whatsapp.templates.footerLabel")}</Label>
                <Input
                  id="wa-tpl-footer"
                  value={footerText}
                  onChange={(e) => setFooterText(e.target.value)}
                  placeholder={t("whatsapp.templates.footerPlaceholder")}
                />
              </div>

              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Label>{t("whatsapp.templates.buttonsLabel")}</Label>
                  <div className="flex flex-wrap gap-1.5">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={quickReplyCount >= 3}
                      onClick={() => addButton("QUICK_REPLY")}
                    >
                      {t("whatsapp.templates.addQuickReply")}
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={actionButtonCount >= 2}
                      onClick={() => addButton("URL")}
                    >
                      {t("whatsapp.templates.addUrlButton")}
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={actionButtonCount >= 2}
                      onClick={() => addButton("PHONE_NUMBER")}
                    >
                      {t("whatsapp.templates.addPhoneButton")}
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      disabled={flowButtonCount >= 1}
                      onClick={() => addButton("FLOW")}
                    >
                      {t("whatsapp.templates.addFlowButton")}
                    </Button>
                  </div>
                </div>
                <p className="text-[11px] text-fg-muted">
                  {t("whatsapp.templates.buttonsHint")}
                </p>

                {buttons.map((btn, idx) => (
                  <div
                    key={idx}
                    className="space-y-2 rounded-md border border-glass bg-surface p-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-fg">
                        {btn.type === "QUICK_REPLY"
                          ? t("whatsapp.templates.quickReplyLabel")
                          : btn.type === "URL"
                            ? t("whatsapp.templates.urlButtonLabel")
                            : btn.type === "FLOW"
                              ? t("whatsapp.templates.flowButtonLabel")
                              : t("whatsapp.templates.phoneButtonLabel")}
                      </span>
                      <button
                        type="button"
                        onClick={() => removeButton(idx)}
                        aria-label={t("whatsapp.templates.removeButtonAria", {
                          index: idx + 1,
                        })}
                        className="rounded p-1 text-xs text-fg-muted hover:text-danger"
                      >
                        {t("whatsapp.templates.removeButton")}
                      </button>
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor={`wa-tpl-btn-text-${idx}`}>
                        {t("whatsapp.templates.buttonTextLabel")}
                      </Label>
                      <Input
                        id={`wa-tpl-btn-text-${idx}`}
                        value={btn.text}
                        onChange={(e) =>
                          updateButton(idx, { text: e.target.value })
                        }
                        placeholder={t("whatsapp.templates.buttonTextPlaceholder")}
                      />
                    </div>
                    {btn.type === "URL" ? (
                      <div className="space-y-2">
                        <div className="space-y-1">
                          <Label htmlFor={`wa-tpl-btn-url-${idx}`}>
                            {t("whatsapp.templates.buttonUrlLabel")}
                          </Label>
                          <Input
                            id={`wa-tpl-btn-url-${idx}`}
                            value={btn.url}
                            onChange={(e) =>
                              updateButton(idx, { url: e.target.value })
                            }
                            placeholder={t("whatsapp.templates.buttonUrlPlaceholder")}
                          />
                        </div>
                        {btn.url.includes("{{1}}") ? (
                          <div className="space-y-1">
                            <Label htmlFor={`wa-tpl-btn-urlex-${idx}`}>
                              {t("whatsapp.templates.buttonUrlExampleLabel")}
                            </Label>
                            <Input
                              id={`wa-tpl-btn-urlex-${idx}`}
                              value={btn.urlExample}
                              onChange={(e) =>
                                updateButton(idx, {
                                  urlExample: e.target.value,
                                })
                              }
                              placeholder={t(
                                "whatsapp.templates.buttonUrlExamplePlaceholder",
                              )}
                            />
                          </div>
                        ) : null}
                      </div>
                    ) : null}
                    {btn.type === "FLOW" ? (
                      <TemplateFormButtonField
                        accountId={accountId}
                        idx={idx}
                        formId={btn.formId}
                        hasMetaFlow={Boolean(btn.flow)}
                        onChange={(formId) => updateButton(idx, { formId })}
                      />
                    ) : null}
                    {btn.type === "PHONE_NUMBER" ? (
                      <div className="space-y-1">
                        <Label htmlFor={`wa-tpl-btn-phone-${idx}`}>
                          {t("whatsapp.templates.buttonPhoneLabel")}
                        </Label>
                        <Input
                          id={`wa-tpl-btn-phone-${idx}`}
                          value={btn.phoneNumber}
                          onChange={(e) =>
                            updateButton(idx, { phoneNumber: e.target.value })
                          }
                          placeholder={t("whatsapp.templates.buttonPhonePlaceholder")}
                        />
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>

              <p className="text-xs text-fg-muted">
                {t("whatsapp.templates.reviewNotice")}
              </p>

              <div className="flex items-center gap-2 pt-1">
                <Button
                  type="submit"
                  size="sm"
                  loading={isSaving}
                  disabled={nameTouchedInvalid}
                >
                  {t("whatsapp.templates.saveTemplate")}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={closeEditor}
                  disabled={isSaving}
                >
                  {t("whatsapp.common.cancel")}
                </Button>
              </div>
            </div>

            <div className="space-y-2 lg:sticky lg:top-4 lg:self-start">
              <p className="text-xs font-medium text-fg-muted">
                {t("whatsapp.templates.previewHeading")}
              </p>
              <WhatsappTemplatePreview
                framed
                businessName={inboxName}
                header={headerText}
                headerValues={{ "1": headerExample }}
                headerMedia={
                  headerFormat === "TEXT"
                    ? undefined
                    : {
                        format: headerFormat,
                        url: headerSample?.previewUrl,
                        name: headerSample?.name,
                      }
                }
                body={bodyText}
                bodyValues={bodyExamples}
                footer={footerText}
                buttons={buttons.map((b) => ({
                  type: b.type,
                  text: b.text,
                  url: b.url,
                  phone_number: b.phoneNumber,
                }))}
              />
            </div>
          </form>
        </div>
      ) : null}

      {templatesQ.isLoading ? (
        <p className="py-4 text-center text-sm text-fg-muted">
          {t("whatsapp.templates.loading")}
        </p>
      ) : templatesQ.isError ? (
        <ErrorState
          compact
          message={t("whatsapp.templates.loadError")}
          onRetry={() => void templatesQ.refetch()}
          retrying={templatesQ.isFetching}
        />
      ) : templates.length === 0 ? (
        <p className="py-4 text-center text-sm text-fg-muted">
          {t("whatsapp.templates.empty")}
        </p>
      ) : (
        <ul className="glass-card divide-y divide-glass overflow-hidden rounded-md">
          {templates.map((tpl) => {
            const statusUpper = (tpl.status ?? "").toUpperCase();
            const meta = STATUS_META[statusUpper];
            const badge = meta
              ? { label: t(meta.labelKey), className: meta.className }
              : {
                  label: tpl.status || t("whatsapp.templates.unknownStatus"),
                  className: "border border-glass bg-surface-2 text-fg-muted",
                };
            const rejectedReason =
              statusUpper === "REJECTED" || tpl.rejected_reason
                ? translateRejectedReason(tpl.rejected_reason, t)
                : null;
            const fileHeader = headerFileFormat(tpl);
            return (
              <li
                key={tpl.id ?? `${tpl.name}:${tpl.language}`}
                className="flex flex-wrap items-start justify-between gap-3 px-4 py-3"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-fg">
                      {tpl.name}
                    </span>
                    {tpl.language ? (
                      <span className="rounded bg-surface-2 px-1.5 py-0.5 text-xs text-fg-muted">
                        {tpl.language}
                      </span>
                    ) : null}
                    {tpl.category ? (
                      <span className="rounded bg-surface-2 px-1.5 py-0.5 text-xs text-fg-muted">
                        {categoryLabel(tpl.category, t)}
                      </span>
                    ) : null}
                    {fileHeader ? (
                      <span className="rounded bg-surface-2 px-1.5 py-0.5 text-xs text-fg-muted">
                        {t(HEADER_TYPE_KEYS[fileHeader])}
                      </span>
                    ) : null}
                    <span
                      className={cn(
                        "rounded-pill px-2 py-0.5 text-xs font-medium",
                        badge.className,
                      )}
                    >
                      {badge.label}
                    </span>
                  </div>
                  {tpl.body_text ? (
                    <p className="line-clamp-2 whitespace-pre-wrap text-xs text-fg-muted">
                      {tpl.body_text}
                    </p>
                  ) : null}
                  {rejectedReason ? (
                    <p className="text-xs text-danger">
                      {t("whatsapp.templates.rejectedReasonPrefix", {
                        reason: rejectedReason,
                      })}
                    </p>
                  ) : null}
                </div>

                {isAdmin ? (
                  <div className="flex shrink-0 items-center gap-1.5">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => openEdit(tpl)}
                    >
                      <Pencil className="h-3.5 w-3.5" aria-hidden />
                      {t("whatsapp.common.edit")}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      loading={deleteMutation.isPending}
                      onClick={() => void handleDelete(tpl)}
                      className="text-danger hover:text-danger"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                      {t("whatsapp.common.delete")}
                    </Button>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
