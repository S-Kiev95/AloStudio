import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

export type GuardianStatus = "ok" | "watch" | "problem";

export type GuardianFinding = { level: GuardianStatus; text: string };

export type GuardianTopError = { service: string; text: string; count: number };

export type GuardianFacts = {
  window_hours?: number;
  unavailable?: string[];
  prometheus?: {
    disk_pct?: number | null;
    mem_available_min_pct?: number | null;
    cpu_max_pct?: number | null;
    queue_max?: number | null;
    cert_days?: number | null;
  };
  loki?: {
    http_5xx?: number;
    tracebacks?: Record<string, number>;
    ssh_failed?: number;
    fail2ban_bans?: number;
    top_errors?: GuardianTopError[];
  };
  backups?: { configured?: boolean; hours_since_ok?: number | null };
};

export type GuardianReport = {
  id: number;
  created_at: string | null;
  period_start: string;
  period_end: string;
  status: GuardianStatus;
  findings: GuardianFinding[];
  summary: string;
  /** The model that wrote the summary; empty when written without AI. */
  model: string;
  trigger: "schedule" | "manual";
  /** Only on the latest report. */
  facts?: GuardianFacts;
};

const KEY = ["guardian-reports"];
const PATH = "/api/v1/installation/guardian/reports";

export function useGuardianReports() {
  return useQuery({
    queryKey: KEY,
    queryFn: () =>
      apiFetch<{ enabled: boolean; payload: GuardianReport[] }>(PATH),
    // 401 here means "not the operator", which retrying won't fix.
    retry: false,
  });
}

export function useRunGuardianReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<GuardianReport>(PATH, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  });
}

export type GuardianActionKind = "restore_test" | "restart" | "clear_queue";

export type GuardianActionStatus =
  | "pending"
  | "running"
  | "done"
  | "failed"
  | "cancelled"
  | "expired";

export type GuardianAction = {
  id: number;
  kind: GuardianActionKind;
  /** The service for a restart (backend, worker, panel); empty otherwise. */
  target: string;
  status: GuardianActionStatus;
  created_at: string | null;
  confirmed_at: string | null;
  finished_at: string | null;
  result: string;
};

/** What the owner asked the Guardian to do on Telegram (etapa 4). */
export function useGuardianActions() {
  return useQuery({
    queryKey: ["guardian-actions"],
    queryFn: () =>
      apiFetch<{ enabled: boolean; payload: GuardianAction[] }>(
        "/api/v1/installation/guardian/actions",
      ),
    retry: false,
  });
}
