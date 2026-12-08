"use client";

import { Paperclip, X } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { uploadAttachment } from "@/lib/api/uploads";
import type {
  WhatsappHeaderFileFormat,
  WhatsappTemplate,
} from "@/lib/api/whatsapp-templates";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

/** The file a template's header carries when it is sent, already in our
 *  store (`processed_params.header` takes its url, type and name). */
export type TemplateHeaderFile = {
  media_url: string;
  media_type: "image" | "video" | "document";
  media_name: string;
  /** Local preview of an image (object URL) for the bubble. */
  previewUrl?: string;
};

const FILE_FORMATS: WhatsappHeaderFileFormat[] = ["IMAGE", "VIDEO", "DOCUMENT"];

/** What Meta takes for each file header: picker filter and size. */
export const HEADER_FILE_ACCEPT: Record<WhatsappHeaderFileFormat, string> = {
  IMAGE: "image/jpeg,image/png",
  VIDEO: "video/mp4",
  DOCUMENT: "application/pdf",
};

export function isHeaderFileFormat(
  format: string | null | undefined,
): format is WhatsappHeaderFileFormat {
  return FILE_FORMATS.includes((format ?? "").toUpperCase() as WhatsappHeaderFileFormat);
}

/** IMAGE / VIDEO / DOCUMENT when the template's header takes a file. */
export function headerFileFormat(
  tpl: WhatsappTemplate | null | undefined,
): WhatsappHeaderFileFormat | null {
  const format = tpl?.header_format?.toUpperCase();
  return isHeaderFileFormat(format) ? format : null;
}

/** `processed_params.header` of a send: the header's file, or the value of
 *  its text `{{1}}`; nothing when the template's header takes neither. */
export function templateHeaderParams(
  tpl: WhatsappTemplate,
  file: TemplateHeaderFile | null,
  headerVar: string,
): Record<string, string> | undefined {
  if (headerFileFormat(tpl)) {
    return file
      ? { media_url: file.media_url, media_type: file.media_type, media_name: file.media_name }
      : undefined;
  }
  const value = headerVar.trim();
  return (tpl.header_variables ?? []).length > 0 && value ? { "1": value } : undefined;
}

/** The other way around: the header of a saved send, back in the fields. */
export function headerFromParams(header: Record<string, string> | null | undefined): {
  file: TemplateHeaderFile | null;
  headerVar: string;
} {
  if (header?.media_url) {
    const type = header.media_type;
    return {
      file: {
        media_url: header.media_url,
        media_type: type === "video" || type === "document" ? type : "image",
        media_name: header.media_name ?? "",
      },
      headerVar: "",
    };
  }
  return { file: null, headerVar: header?.["1"] ?? "" };
}

/** Frees the local preview of a picked file once it's no longer shown. */
export function releaseHeaderFile(file: TemplateHeaderFile | null) {
  if (file?.previewUrl) URL.revokeObjectURL(file.previewUrl);
}

/** Whether the header part of a send is filled in. */
export function templateHeaderReady(
  tpl: WhatsappTemplate | null | undefined,
  file: TemplateHeaderFile | null,
  headerVar: string,
): boolean {
  if (!tpl) return false;
  if (headerFileFormat(tpl)) return file !== null;
  return (tpl.header_variables ?? []).length === 0 || headerVar.trim().length > 0;
}

/** The header as the preview bubble shows it: the picked file, or the
 *  header text with its `{{1}}` filled. */
export function headerPreviewProps(
  tpl: WhatsappTemplate | null | undefined,
  file: TemplateHeaderFile | null,
  headerVar: string,
) {
  const format = headerFileFormat(tpl);
  if (format) {
    return {
      headerMedia: { format, url: file?.previewUrl ?? null, name: file?.media_name ?? null },
    };
  }
  return { header: tpl?.header_text ?? null, headerValues: { "1": headerVar } };
}

const MEDIA_TYPE: Record<WhatsappHeaderFileFormat, TemplateHeaderFile["media_type"]> = {
  IMAGE: "image",
  VIDEO: "video",
  DOCUMENT: "document",
};

export const HEADER_FILE_LABEL_KEYS: Record<WhatsappHeaderFileFormat, MessageKey> = {
  IMAGE: "whatsapp.templates.headerFile.label.IMAGE",
  VIDEO: "whatsapp.templates.headerFile.label.VIDEO",
  DOCUMENT: "whatsapp.templates.headerFile.label.DOCUMENT",
};

/** Types and size Meta takes, shown next to the file pickers. */
export const HEADER_FILE_HINT_KEYS: Record<WhatsappHeaderFileFormat, MessageKey> = {
  IMAGE: "whatsapp.templates.headerSampleHint.IMAGE",
  VIDEO: "whatsapp.templates.headerSampleHint.VIDEO",
  DOCUMENT: "whatsapp.templates.headerSampleHint.DOCUMENT",
};

/** What a template's header asks for when it is sent: its file (image,
 *  video or document, uploaded to our store) or the value of its `{{1}}`.
 *  Nothing for a header without either. */
export function TemplateHeaderFields({
  accountId,
  template,
  idPrefix,
  file,
  onFileChange,
  headerVar,
  onHeaderVarChange,
}: {
  accountId: string;
  template: WhatsappTemplate;
  idPrefix: string;
  file: TemplateHeaderFile | null;
  onFileChange: (file: TemplateHeaderFile | null) => void;
  headerVar: string;
  onHeaderVarChange: (value: string) => void;
}) {
  const t = useT();
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(false);
  const format = headerFileFormat(template);

  async function onPick(picked: File | undefined) {
    if (!picked || !format) return;
    setError(false);
    setUploading(true);
    try {
      const up = await uploadAttachment(accountId, picked);
      onFileChange({
        media_url: up.external_url,
        media_type: MEDIA_TYPE[format],
        media_name: picked.name,
        previewUrl: format === "IMAGE" ? URL.createObjectURL(picked) : undefined,
      });
    } catch {
      setError(true);
    } finally {
      setUploading(false);
    }
  }

  function remove() {
    releaseHeaderFile(file);
    onFileChange(null);
  }

  if (!format) {
    if ((template.header_variables ?? []).length === 0) return null;
    return (
      <div className="space-y-1">
        <Label htmlFor={`${idPrefix}-header-var`}>
          {t("whatsapp.templates.headerFile.variableLabel", { n: 1 })}
        </Label>
        <Input
          id={`${idPrefix}-header-var`}
          value={headerVar}
          onChange={(e) => onHeaderVarChange(e.target.value)}
          placeholder={template.header_text ?? undefined}
        />
      </div>
    );
  }

  return (
    <div className="space-y-1.5">
      <p className="text-sm font-medium text-fg">
        {t(HEADER_FILE_LABEL_KEYS[format])}
      </p>
      {file ? (
        <div className="flex items-center gap-2 rounded-md border border-glass bg-surface px-2.5 py-1.5 text-xs text-fg">
          <Paperclip className="h-3.5 w-3.5 shrink-0 text-fg-muted" aria-hidden />
          <span className="min-w-0 flex-1 truncate">{file.media_name}</span>
          <button
            type="button"
            onClick={remove}
            aria-label={t("whatsapp.templates.headerFile.remove")}
            className="relative rounded p-0.5 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:text-danger"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            loading={uploading}
            onClick={() => fileRef.current?.click()}
          >
            <Paperclip className="h-3.5 w-3.5" aria-hidden />
            {t("whatsapp.templates.headerFile.pick")}
          </Button>
          <span className="text-[11px] text-fg-muted">
            {t(HEADER_FILE_HINT_KEYS[format])}
          </span>
        </div>
      )}
      <input
        ref={fileRef}
        id={`${idPrefix}-header-file`}
        type="file"
        accept={HEADER_FILE_ACCEPT[format]}
        className="hidden"
        aria-label={t(HEADER_FILE_LABEL_KEYS[format])}
        onChange={(e) => {
          const picked = e.target.files?.[0];
          e.target.value = "";
          void onPick(picked);
        }}
      />
      {error ? (
        <p role="alert" className="text-xs text-danger">
          {t("whatsapp.templates.headerFile.error")}
        </p>
      ) : null}
    </div>
  );
}
