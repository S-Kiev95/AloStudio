import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "./errors";
import { apiFetch } from "./fetcher";

/** An approved WhatsApp template as the composer needs it. `variables` is the
 *  sorted, distinct `{{n}}` positions in the body — one input each.
 *  `header_format` IMAGE / VIDEO / DOCUMENT means the header takes a file at
 *  send time; a TEXT header may take `header_variables` (Meta allows one). */
export type WhatsappTemplate = {
  name: string;
  language: string | null;
  status: string;
  category: string | null;
  body_text: string | null;
  variables: number[];
  header_format?: string | null;
  header_text?: string | null;
  header_variables?: number[];
  /** Its quick-reply buttons, in order; a poll can ride on them (F20). */
  quick_replies?: string[];
};

/** Header formats that carry a file. */
export type WhatsappHeaderFileFormat = "IMAGE" | "VIDEO" | "DOCUMENT";

export type WhatsappTemplateCategory =
  | "UTILITY"
  | "MARKETING"
  | "AUTHENTICATION";

export type WhatsappTemplateButton =
  | { type: "QUICK_REPLY"; text: string }
  | {
      type: "URL";
      text: string;
      url: string;
      example?: string[];
    }
  | {
      type: "PHONE_NUMBER";
      text: string;
      phone_number: string;
    }
  | {
      /** Opens a WhatsApp form (F20). On save, `form_id` names one of the
       *  account's forms: the server publishes it on Meta and sends its
       *  `flow_id` instead. */
      type: "FLOW";
      text: string;
      form_id?: number;
      flow_id?: string | number;
      flow_action?: string;
      navigate_screen?: string;
    };

export type WhatsappTemplateComponent =
  | {
      type: "HEADER";
      format?: "TEXT" | WhatsappHeaderFileFormat | string;
      text?: string;
      /** `header_handle`: the uploaded sample of a file header (Meta's own
       *  URL to it once synced). */
      example?: { header_text?: string[]; header_handle?: string[] };
    }
  | {
      type: "BODY";
      text: string;
      example?: { body_text?: string[][] };
    }
  | {
      type: "FOOTER";
      text: string;
    }
  | {
      type: "BUTTONS";
      buttons: WhatsappTemplateButton[];
    };

/** Full template returned by `GET ?status=all` and management mutations. */
export type WhatsappTemplateFull = WhatsappTemplate & {
  id: string | null;
  rejected_reason?: string | null;
  quality_score?: unknown;
  components?: WhatsappTemplateComponent[];
};

export type CreateWhatsappTemplateInput = {
  name: string;
  category: WhatsappTemplateCategory;
  language: string;
  components: WhatsappTemplateComponent[];
};

export type EditWhatsappTemplateInput = {
  id: string;
  category?: WhatsappTemplateCategory;
  components: WhatsappTemplateComponent[];
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";

function base(accountId: string, inboxId: number): string {
  return `/api/v1/accounts/${accountId}/inboxes/${inboxId}/whatsapp/templates`;
}

/** Cached approved templates for a WhatsApp inbox. */
export function useWhatsappTemplates(
  accountId: string,
  inboxId: number | null,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ["whatsapp-templates", accountId, inboxId],
    queryFn: () =>
      apiFetch<{ templates: WhatsappTemplate[]; last_updated: number | null }>(
        base(accountId, inboxId as number),
      ),
    enabled: enabled && inboxId != null,
    retry: false,
  });
}

/** All templates (`?status=all`) for the inbox settings management panel. */
export function useAllWhatsappTemplates(
  accountId: string,
  inboxId: number | null,
  enabled = true,
) {
  return useQuery({
    queryKey: ["whatsapp-templates", accountId, inboxId, "all"],
    queryFn: () =>
      apiFetch<{
        templates: WhatsappTemplateFull[];
        last_updated: number | null;
      }>(`${base(accountId, inboxId as number)}?status=all`),
    enabled: enabled && inboxId != null,
    retry: false,
  });
}

/** Refresh the cached templates from Meta. */
export function useSyncWhatsappTemplates(
  accountId: string,
  inboxId: number | null,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ templates: WhatsappTemplate[] }>(
        `${base(accountId, inboxId as number)}/sync`,
        { method: "POST" },
      ),
    onSuccess: () =>
      qc.invalidateQueries({
        queryKey: ["whatsapp-templates", accountId, inboxId],
      }),
  });
}

function updateCachedAllTemplates(
  qc: ReturnType<typeof useQueryClient>,
  accountId: string,
  inboxId: number | null,
  templates?: WhatsappTemplateFull[],
) {
  if (Array.isArray(templates)) {
    qc.setQueryData<{
      templates: WhatsappTemplateFull[];
      last_updated: number | null;
    }>(["whatsapp-templates", accountId, inboxId, "all"], (old) => ({
      templates,
      last_updated: old?.last_updated ?? Math.floor(Date.now() / 1000),
    }));
  } else {
    void qc.invalidateQueries({
      queryKey: ["whatsapp-templates", accountId, inboxId, "all"],
    });
  }
  void qc.invalidateQueries({
    queryKey: ["whatsapp-templates", accountId, inboxId],
    exact: true,
  });
}

/** Submit a new template to Meta for review (admin only). */
export function useCreateWhatsappTemplate(
  accountId: string,
  inboxId: number | null,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateWhatsappTemplateInput) =>
      apiFetch<{
        result: Record<string, unknown>;
        templates: WhatsappTemplateFull[];
      }>(base(accountId, inboxId as number), {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: (data) =>
      updateCachedAllTemplates(qc, accountId, inboxId, data?.templates),
  });
}

/** Edit an existing template on Meta (admin only; sends it back to review). */
export function useEditWhatsappTemplate(
  accountId: string,
  inboxId: number | null,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...payload }: EditWhatsappTemplateInput) =>
      apiFetch<{
        result: Record<string, unknown>;
        templates: WhatsappTemplateFull[];
      }>(`${base(accountId, inboxId as number)}/${encodeURIComponent(id)}`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) =>
      updateCachedAllTemplates(qc, accountId, inboxId, data?.templates),
  });
}

export const useUpdateWhatsappTemplate = useEditWhatsappTemplate;

/** Delete a template on Meta (admin only). */
export function useDeleteWhatsappTemplate(
  accountId: string,
  inboxId: number | null,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch<{ templates: WhatsappTemplateFull[] }>(
        `${base(accountId, inboxId as number)}/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      ),
    onSuccess: (data) =>
      updateCachedAllTemplates(qc, accountId, inboxId, data?.templates),
  });
}

/** Upload the sample of a header image, video or document (admin only):
 *  multipart through our API, which hands it to Meta for a handle that goes
 *  in the template's `example.header_handle`. */
export function useUploadTemplateHeaderSample(
  accountId: string,
  inboxId: number | null,
) {
  return useMutation({
    mutationFn: async ({
      file,
      format,
    }: {
      file: File;
      format: WhatsappHeaderFileFormat;
    }) => {
      const form = new FormData();
      form.append("header_format", format);
      form.append("file", file, file.name);
      const res = await fetch(
        `${API_BASE}${base(accountId, inboxId as number)}/header_sample`,
        { method: "POST", body: form },
      );
      const body = (await res.json().catch(() => ({}))) as {
        handle?: string;
        message?: string;
      };
      if (!res.ok || !body.handle) {
        throw new ApiError(
          res.status,
          body.message ?? "No se pudo subir el ejemplo.",
          body,
        );
      }
      return body.handle;
    },
  });
}
