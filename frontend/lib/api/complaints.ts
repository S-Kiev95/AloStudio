import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** Complaints (reclamos) the chat and voice AIs took once the customer said
 *  who they are; a person reviews them in CRM → Reclamos. */
export type ComplaintStatus =
  | "new"
  | "in_review"
  | "resolved"
  | "not_pertinent"
  | "rejected_identity";
export type ComplaintVia = "chat" | "call";
/** Who they said they are against their contact card. */
export type ComplaintIdentity = "match" | "mismatch" | "unknown";
/** The AI's view of whether it falls within the business's rules. */
export type ComplaintVerdict = "likely" | "unlikely" | "unclear";
export type ComplaintAssessmentStatus = "pending" | "done" | "failed" | "off";

export const COMPLAINT_STATUSES: ComplaintStatus[] = [
  "new",
  "in_review",
  "resolved",
  "not_pertinent",
  "rejected_identity",
];
export const OPEN_STATUSES: ComplaintStatus[] = ["new", "in_review"];
export const NOTES_MAX = 4000;
export const ID_LABEL_MAX = 80;
export const ASK_FOR_MAX = 1000;
export const RULES_MAX = 4000;
export const PAGE_SIZE = 25;

export type Complaint = {
  id: number;
  number: number;
  /** «R-0007», what the customer was told. */
  code: string;
  via: ComplaintVia;
  status: ComplaintStatus;
  claimed_name: string;
  claimed_id: string;
  /** What the datum was («cédula», «número de socio»…). */
  id_label: string;
  identity: ComplaintIdentity;
  /** Each comparison: ``name`` and, when the business picked a field,
   *  ``id``; ``unproved`` when nobody proved who they are (a website's chat
   *  without a verified email). */
  identity_detail: { name?: ComplaintIdentity; id?: ComplaintIdentity; unproved?: boolean } | null;
  /** A person's check: true, false, or null not reviewed yet. */
  identity_verified: boolean | null;
  subject: string;
  detail: string;
  request: string | null;
  assessment: ComplaintVerdict | null;
  assessment_reason: string | null;
  assessment_status: ComplaintAssessmentStatus;
  notes: string | null;
  contact: { id: number; name: string | null; phone_number: string | null; email: string | null } | null;
  conversation_display_id: number | null;
  inbox_id: number | null;
  inbox_name: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  closed_at: string | null;
  created_at: string;
};

export type ComplaintFilters = {
  /** ``open``: new or in review. */
  status?: ComplaintStatus | "open";
  via?: ComplaintVia;
  identity?: ComplaintIdentity;
  /** One verdict, or ``none`` for the ones without a view. */
  assessment?: ComplaintVerdict | "none";
  q?: string;
  contact_id?: number;
  page?: number;
};

export type ComplaintList = {
  payload: Complaint[];
  meta: {
    count: number;
    page: number;
    per_page: number;
    /** How many there are in each status (the account, not the filters). */
    by_status: Partial<Record<ComplaintStatus, number>>;
  };
};

export type ComplaintReview = {
  status?: ComplaintStatus;
  identity_verified?: boolean | null;
  notes?: string;
};

export type ComplaintSettings = {
  enabled: boolean;
  /** The datum asked for besides the full name; "" for the default. */
  id_label: string;
  default_id_label: string;
  /** The card's field it is compared with: ``email``, ``phone`` or
   *  ``attr:<key>`` (a contact attribute); null: only the name. */
  id_field: string | null;
  /** What else the AI asks. */
  ask_for: string;
  /** What the business accepts, deadlines…: the AI's view reads them. */
  rules: string;
  /** The background view needs OpenAI (Ajustes → Instalación). */
  assessment_available: boolean;
};

export type ComplaintSettingsInput = Omit<
  ComplaintSettings,
  "default_id_label" | "assessment_available"
>;

function base(accountId: string): string {
  return `/api/v1/accounts/${accountId}/complaints`;
}

function query(filters: ComplaintFilters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function useComplaints(accountId: string, filters: ComplaintFilters) {
  return useQuery({
    queryKey: ["complaints", accountId, "list", filters] as const,
    queryFn: () => apiFetch<ComplaintList>(`${base(accountId)}${query(filters)}`),
    placeholderData: (prev) => prev,
  });
}

export function useComplaint(accountId: string, complaintId: number) {
  return useQuery({
    queryKey: ["complaints", accountId, "one", complaintId] as const,
    queryFn: () => apiFetch<Complaint>(`${base(accountId)}/${complaintId}`),
    // The AI's view comes in the background, seconds after it was taken.
    refetchInterval: (q) => (q.state.data?.assessment_status === "pending" ? 5_000 : false),
  });
}

function useSettle(accountId: string) {
  const qc = useQueryClient();
  return (saved: Complaint) => {
    qc.setQueryData(["complaints", accountId, "one", saved.id], saved);
    qc.invalidateQueries({ queryKey: ["complaints", accountId, "list"] });
  };
}

export function useReviewComplaint(accountId: string, complaintId: number) {
  const settle = useSettle(accountId);
  return useMutation({
    mutationFn: (input: ComplaintReview) =>
      apiFetch<Complaint>(`${base(accountId)}/${complaintId}`, {
        method: "PATCH",
        body: JSON.stringify(input),
      }),
    onSuccess: settle,
  });
}

export function useAssessComplaint(accountId: string, complaintId: number) {
  const settle = useSettle(accountId);
  return useMutation({
    mutationFn: () =>
      apiFetch<Complaint>(`${base(accountId)}/${complaintId}/assess`, { method: "POST" }),
    onSuccess: settle,
  });
}

export function useDeleteComplaint(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (complaintId: number) =>
      apiFetch<{ deleted: boolean }>(`${base(accountId)}/${complaintId}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["complaints", accountId] }),
  });
}

function settingsKey(accountId: string) {
  return ["complaints", accountId, "settings"] as const;
}

export function useComplaintSettings(accountId: string) {
  return useQuery({
    queryKey: settingsKey(accountId),
    queryFn: () => apiFetch<ComplaintSettings>(`${base(accountId)}/settings`),
    staleTime: 60_000,
  });
}

export function useSaveComplaintSettings(accountId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: ComplaintSettingsInput) =>
      apiFetch<ComplaintSettings>(`${base(accountId)}/settings`, {
        method: "PUT",
        body: JSON.stringify(input),
      }),
    onSuccess: (saved) => qc.setQueryData(settingsKey(accountId), saved),
  });
}

/** Our wording for what the backend refused, by its code. */
export function complaintProblemKey(err: unknown): string {
  const code = (err as { body?: { code?: unknown } })?.body?.code;
  if (typeof code === "string" && code.startsWith("complaints.")) {
    return `complaints.problems.${code.slice("complaints.".length)}`;
  }
  return "complaints.problems.failed";
}
