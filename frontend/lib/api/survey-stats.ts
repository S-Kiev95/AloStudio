import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "./fetcher";

/** The statistics of a WhatsApp poll or form (F20): who got it and who
 *  answered, how fast, when, from which source, and what each question's
 *  answers say, in a period and from one source. Administrators only. */

/** The period (Unix seconds, ``null`` = open) and the source (``null`` =
 *  every one: ``chat``, ``instagram``, ``campaign:12``, ``other``). */
export type SurveyQuery = {
  since: number | null;
  until: number | null;
  source: string | null;
};

export type SurveyCount = { count: number; percent: number | null };

export type SurveyFunnel = {
  messages: number;
  failed: number;
  reached: number;
  delivered: number;
  read: number;
  answered: number;
  pending: number;
  delivery_rate: number | null;
  read_rate: number | null;
  response_rate: number | null;
};

export type SurveySource = {
  key: string;
  /** A campaign's title; the others are named by the panel. */
  label: string | null;
  messages: number;
  reached: number;
  read: number;
  answered: number;
  response_rate: number | null;
  answers: number;
};

export type SurveyQuestionStats = {
  key: string;
  label: string | null;
  type: string;
  required: boolean;
  answered: number;
  skipped: number;
  answered_rate: number | null;
  // Option questions
  options?: Array<{ option: string } & SurveyCount>;
  avg_picked?: number | null;
  // Numbers
  avg?: number | null;
  median?: number | null;
  min?: number | null;
  max?: number | null;
  /** From ``low`` to ``high``; one value when they're the same. */
  buckets?: Array<{ low: number; high: number } & SurveyCount>;
  // Dates
  earliest?: string | null;
  latest?: string | null;
  by_month?: Array<{ month: string } & SurveyCount>;
  // Texts
  distinct?: number;
  top?: Array<{ value: string } & SurveyCount>;
  recent?: string[];
  domains?: Array<{ value: string } & SurveyCount>;
};

export type SurveyBreakdownRow = {
  section: string;
  item: string;
  value: string | number | null;
  percent: number | null;
};

export type SurveyStats = {
  funnel: SurveyFunnel;
  answers: { total: number; contacts: number; repeat_contacts?: number };
  timing: {
    measured: number;
    median_minutes: number | null;
    within_hour: number;
    within_day: number;
    later: number;
  };
  by_day: Array<{ date: string; sends: number; answers: number }>;
  /** Answers per weekday (Monday first) and hour, in the viewer's zone. */
  by_weekday_hour: number[][];
  sources: SurveySource[];
  questions: SurveyQuestionStats[];
  breakdown: SurveyBreakdownRow[];
};

export type FormCrosstab = {
  row: { key: string; label: string | null; options: string[] };
  column: { key: string; label: string | null; options: string[] };
  total: number;
  rows: Array<{ option: string; total: number; cells: SurveyCount[] }>;
  column_totals: Array<{ option: string } & SurveyCount>;
};

function params(query: SurveyQuery, extra: Record<string, string> = {}): string {
  const sp = new URLSearchParams(extra);
  if (query.since != null) sp.set("since", String(query.since));
  if (query.until != null) sp.set("until", String(query.until));
  if (query.source) sp.set("source", query.source);
  // Days and hours in the viewer's zone, like the reports.
  sp.set("timezone_offset", String(-new Date().getTimezoneOffset() / 60));
  return sp.toString();
}

function pollBase(accountId: string, pollId: number): string {
  return `/api/v1/accounts/${accountId}/polls/${pollId}`;
}

function formBase(accountId: string, formId: number): string {
  return `/api/v1/accounts/${accountId}/forms/${formId}`;
}

function download(path: string): string {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";
  return `${apiBase}${path}`;
}

export function pollStatsExportUrl(
  accountId: string,
  pollId: number,
  query: SurveyQuery,
  format: "csv" | "xlsx",
): string {
  return download(`${pollBase(accountId, pollId)}/stats/export?${params(query, { format })}`);
}

export function formStatsExportUrl(
  accountId: string,
  formId: number,
  query: SurveyQuery,
  format: "csv" | "xlsx",
): string {
  return download(`${formBase(accountId, formId)}/stats/export?${params(query, { format })}`);
}

export function formCrosstabExportUrl(
  accountId: string,
  formId: number,
  row: string,
  column: string,
  query: SurveyQuery,
  format: "csv" | "xlsx",
): string {
  return download(
    `${formBase(accountId, formId)}/crosstab/export?${params(query, { row, column, format })}`,
  );
}

export function usePollStats(accountId: string, pollId: number, query: SurveyQuery) {
  return useQuery({
    queryKey: ["poll-stats", accountId, pollId, query.since, query.until, query.source],
    queryFn: () => apiFetch<SurveyStats>(`${pollBase(accountId, pollId)}/stats?${params(query)}`),
    // The last numbers stay while another period or source loads.
    placeholderData: (prev) => prev,
  });
}

export function useFormStats(accountId: string, formId: number, query: SurveyQuery) {
  return useQuery({
    queryKey: ["form-stats", accountId, formId, query.since, query.until, query.source],
    queryFn: () => apiFetch<SurveyStats>(`${formBase(accountId, formId)}/stats?${params(query)}`),
    placeholderData: (prev) => prev,
  });
}

export function useFormCrosstab(
  accountId: string,
  formId: number,
  row: string,
  column: string,
  query: SurveyQuery,
) {
  return useQuery({
    queryKey: ["form-crosstab", accountId, formId, row, column, query.since, query.until, query.source],
    queryFn: () =>
      apiFetch<FormCrosstab>(
        `${formBase(accountId, formId)}/crosstab?${params(query, { row, column })}`,
      ),
    enabled: Boolean(row && column && row !== column),
    placeholderData: (prev) => prev,
  });
}
