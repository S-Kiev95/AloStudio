import { clientT } from "@/lib/i18n/client-t";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, messageFromBody } from "./errors";
import { apiFetch } from "./fetcher";

/** Each account's own documents for its AI agents (F19). Who sees one is
 *  two choices: for the customers (none / all / one) and for the team
 *  (all / some users or teams / administrators only). */
export type KnowledgeCustomers = "none" | "all" | "contact";
export type KnowledgeTeam = "all" | "some" | "admins";
export type KnowledgeStatus = "pending" | "processing" | "ready" | "failed";

export type KnowledgeDocument = {
  id: number;
  title: string;
  filename: string;
  size_bytes: number;
  status: KnowledgeStatus;
  /** Why it could not be read; on a ready one, what was left out
   *  (scanned pages when the server has no OCR). */
  error: string | null;
  customers: KnowledgeCustomers;
  contact_id: number | null;
  contact_name: string | null;
  team: KnowledgeTeam;
  user_ids: number[];
  team_ids: number[];
  chunks_count: number;
  /** An audio or video's length, once heard. */
  duration_seconds: number | null;
  created_at: number | null;
  processed_at: number | null;
};

export type KnowledgeAudience = {
  customers: KnowledgeCustomers;
  contact_id: number | null;
  team: KnowledgeTeam;
  user_ids: number[];
  team_ids: number[];
};

export type KnowledgePiece = { position: number; source: string | null; content: string };

export type KnowledgeResult = {
  document_id: number;
  title: string;
  source: string | null;
  content: string;
};

/** What the account uses, with the plan's caps (null: no cap; 0: not
 *  included). Minutes are of audio and video read this month. */
export type KnowledgeUsage = {
  documents: number;
  bytes: number;
  minutes: number;
  limits: { documents: number | null; mb: number | null; minutes: number | null };
};

/** Who searched: the chat or voice AI, an MCP client, a test in the panel. */
export type KnowledgeVia = "chat" | "voice" | "mcp" | "panel";

/** A search that read from a document: who asked, for which customer. */
export type KnowledgeQueryRow = {
  id: number;
  via: KnowledgeVia;
  user_id: number | null;
  contact_id: number | null;
  contact_name: string | null;
  query: string;
  created_at: number | null;
};

/** «Probar la búsqueda como…»: yourself, a user, a customer or any customer. */
export type KnowledgeSearchAs =
  | { kind: "me" }
  | { kind: "user"; userId: number }
  | { kind: "contact"; contactId: number }
  | { kind: "anyCustomer" };

/** Audio and video: what is said becomes the text. */
const HEARD = [
  ".mp3",
  ".m4a",
  ".wav",
  ".ogg",
  ".oga",
  ".opus",
  ".aac",
  ".flac",
  ".mp4",
  ".mov",
  ".m4v",
  ".webm",
  ".mkv",
  ".avi",
];

/** What the server reads: documents as text; images and scans with OCR;
 *  audio and video by what is said. */
export const KNOWLEDGE_ACCEPT = [
  ".pdf,.docx,.pptx,.xlsx,.xlsm,.csv,.txt,.md,.markdown,.html,.htm",
  ".png,.jpg,.jpeg,.webp,.tif,.tiff,.bmp",
  HEARD.join(","),
].join(",");
export const KNOWLEDGE_MAX_BYTES = 20 * 1024 * 1024;
export const KNOWLEDGE_MAX_HEARD_BYTES = 100 * 1024 * 1024;

/** How big a file may be: audio and video, more. */
export function knowledgeMaxBytes(filename: string): number {
  const name = filename.toLowerCase();
  return HEARD.some((ext) => name.endsWith(ext)) ? KNOWLEDGE_MAX_HEARD_BYTES : KNOWLEDGE_MAX_BYTES;
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/knowledge`;
}

function listKey(accountId: string) {
  return ["knowledge", accountId] as const;
}

function busy(docs: KnowledgeDocument[] | undefined): boolean {
  return (docs ?? []).some((d) => d.status === "pending" || d.status === "processing");
}

/** The documents the user may read, or one customer's (the contact's
 *  card); refreshes while any is being read. */
export function useKnowledgeDocuments(accountId: string, contactId?: number) {
  return useQuery({
    queryKey:
      contactId === undefined ? listKey(accountId) : [...listKey(accountId), "contact", contactId],
    queryFn: async () =>
      (
        await apiFetch<{ documents: KnowledgeDocument[] }>(
          contactId === undefined ? base(accountId) : `${base(accountId)}?contact_id=${contactId}`,
        )
      ).documents,
    refetchInterval: (query) => (busy(query.state.data) ? 4000 : false),
  });
}

export function useUploadKnowledge(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (input: { file: File; title: string } & KnowledgeAudience) => {
      const form = new FormData();
      form.append("file", input.file, input.file.name);
      form.append("title", input.title);
      form.append("customers", input.customers);
      if (input.customers === "contact" && input.contact_id !== null) {
        form.append("contact_id", String(input.contact_id));
      }
      form.append("team", input.team);
      if (input.team === "some") {
        form.append("user_ids", input.user_ids.join(","));
        form.append("team_ids", input.team_ids.join(","));
      }
      const res = await fetch(`${API_BASE}${base(accountId)}`, { method: "POST", body: form });
      const text = await res.text();
      let body: unknown = null;
      if (text) {
        try {
          body = JSON.parse(text);
        } catch {
          body = text;
        }
      }
      if (res.status === 401 && typeof window !== "undefined") {
        window.location.href = "/login";
      }
      if (!res.ok) {
        throw new ApiError(
          res.status,
          messageFromBody(body, clientT()("apiErrors.uploadFailed", { status: res.status })),
          body,
        );
      }
      return body as KnowledgeDocument;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

export function useUpdateKnowledge(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: number; title?: string } & KnowledgeAudience) => {
      const { id, ...patch } = input;
      return apiFetch<KnowledgeDocument>(`${base(accountId)}/${id}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

export function useDeleteKnowledge(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<{ deleted: number }>(`${base(accountId)}/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

export function useReprocessKnowledge(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<KnowledgeDocument>(`${base(accountId)}/${id}/reprocess`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: listKey(accountId) }),
  });
}

/** The text that was read, piece by piece (only when asked for). */
export function useKnowledgeText(accountId: string, id: number | null) {
  return useQuery({
    queryKey: ["knowledge", accountId, "text", id],
    queryFn: async () =>
      (await apiFetch<{ pieces: KnowledgePiece[] }>(`${base(accountId)}/${id}/text`)).pieces,
    enabled: id !== null,
  });
}

/** Documents, megabytes and minutes against the plan's caps. Under the
 *  list's key, so uploading or deleting refreshes it. */
export function useKnowledgeUsage(accountId: string) {
  return useQuery({
    queryKey: [...listKey(accountId), "usage"],
    queryFn: () => apiFetch<KnowledgeUsage>(`${base(accountId)}/usage`),
  });
}

/** The latest searches that read from a document (administrators). */
export function useKnowledgeQueries(accountId: string, id: number | null) {
  return useQuery({
    queryKey: ["knowledge", accountId, "queries", id],
    queryFn: async () =>
      (await apiFetch<{ queries: KnowledgeQueryRow[] }>(`${base(accountId)}/${id}/queries`)).queries,
    enabled: id !== null,
  });
}

export function useKnowledgeSearch(accountId: string) {
  return useMutation({
    mutationFn: async (input: { q: string; as: KnowledgeSearchAs }) => {
      const body: Record<string, unknown> = { q: input.q };
      if (input.as.kind === "user") body.as_user_id = input.as.userId;
      if (input.as.kind === "contact") body.as_contact_id = input.as.contactId;
      if (input.as.kind === "anyCustomer") body.as_any_customer = true;
      return (
        await apiFetch<{ results: KnowledgeResult[] }>(`${base(accountId)}/search`, {
          method: "POST",
          body: JSON.stringify(body),
        })
      ).results;
    },
  });
}
