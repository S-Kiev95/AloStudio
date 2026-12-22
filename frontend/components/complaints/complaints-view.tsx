"use client";

import { MessageSquareWarning, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { selectClassName } from "@/components/ui/select";
import {
  COMPLAINT_STATUSES,
  type Complaint,
  type ComplaintFilters,
  type ComplaintIdentity,
  type ComplaintStatus,
  type ComplaintVerdict,
  type ComplaintVia,
  OPEN_STATUSES,
  PAGE_SIZE,
  useComplaintSettings,
  useComplaints,
} from "@/lib/api/complaints";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { ComplaintStatusBadge, IdentityBadge, VerdictBadge, ViaIcon } from "./complaint-badges";

type StatusFilter = ComplaintStatus | "open" | "";

/** CRM → Reclamos: what the AIs took, newest first, for a person to review. */
export function ComplaintsView({ accountId }: { accountId: string }) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const settings = useComplaintSettings(accountId);
  const [status, setStatus] = useState<StatusFilter>("open");
  const [via, setVia] = useState<ComplaintVia | "">("");
  const [identity, setIdentity] = useState<ComplaintIdentity | "">("");
  const [assessment, setAssessment] = useState<ComplaintVerdict | "none" | "">("");
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);

  // Searched a moment after typing stops.
  useEffect(() => {
    const id = window.setTimeout(() => setQ(typed.trim()), 300);
    return () => window.clearTimeout(id);
  }, [typed]);
  useEffect(() => setPage(1), [status, via, identity, assessment, q]);

  const filters: ComplaintFilters = {
    status: status || undefined,
    via: via || undefined,
    identity: identity || undefined,
    assessment: assessment || undefined,
    q: q || undefined,
    page,
  };
  const { data, isLoading, isError } = useComplaints(accountId, filters);
  const counts = data?.meta.by_status ?? {};
  const open = OPEN_STATUSES.reduce((n, s) => n + (counts[s] ?? 0), 0);
  const all = COMPLAINT_STATUSES.reduce((n, s) => n + (counts[s] ?? 0), 0);
  const pages = Math.max(1, Math.ceil((data?.meta.count ?? 0) / PAGE_SIZE));
  const withCount = (label: string, n: number) => (n > 0 ? `${label} · ${n}` : label);

  return (
    <div className="space-y-4">
      <PageHeader title={t("complaints.pageTitle")} description={t("complaints.intro")} />

      {settings.data && !settings.data.enabled ? (
        <p className="flex flex-wrap items-center gap-2 rounded-xl border border-warning/30 bg-warning/10 px-4 py-3 text-sm text-fg">
          {t("complaints.off")}
          {isAdmin ? (
            <Link
              href={`/accounts/${accountId}/settings/complaints`}
              className="font-medium text-fg underline underline-offset-2"
            >
              {t("complaints.offAction")}
            </Link>
          ) : null}
        </p>
      ) : null}

      <SegmentedControl<StatusFilter>
        ariaLabel={t("complaints.filters.status")}
        size="sm"
        value={status}
        onValueChange={setStatus}
        options={[
          { value: "open", label: withCount(t("complaints.filters.open"), open) },
          ...COMPLAINT_STATUSES.map((s) => ({
            value: s as StatusFilter,
            label: withCount(t(`complaints.statuses.${s}`), counts[s] ?? 0),
          })),
          { value: "", label: withCount(t("complaints.filters.all"), all) },
        ]}
      />

      <div className="flex flex-wrap items-center gap-2">
        <label className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" aria-hidden />
          <span className="sr-only">{t("complaints.search")}</span>
          <Input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={t("complaints.search")}
            maxLength={120}
            className="pl-9"
          />
        </label>
        <select
          aria-label={t("complaints.filters.via")}
          value={via}
          onChange={(e) => setVia(e.target.value as ComplaintVia | "")}
          className={cn(selectClassName(), "w-44")}
        >
          <option value="">{t("complaints.filters.allVias")}</option>
          <option value="chat">{t("complaints.vias.chat")}</option>
          <option value="call">{t("complaints.vias.call")}</option>
        </select>
        <select
          aria-label={t("complaints.filters.identity")}
          value={identity}
          onChange={(e) => setIdentity(e.target.value as ComplaintIdentity | "")}
          className={cn(selectClassName(), "w-52")}
        >
          <option value="">{t("complaints.filters.allIdentities")}</option>
          <option value="match">{t("complaints.identity.match")}</option>
          <option value="mismatch">{t("complaints.identity.mismatch")}</option>
          <option value="unknown">{t("complaints.identity.unknown")}</option>
        </select>
        <select
          aria-label={t("complaints.filters.assessment")}
          value={assessment}
          onChange={(e) => setAssessment(e.target.value as ComplaintVerdict | "none" | "")}
          className={cn(selectClassName(), "w-52")}
        >
          <option value="">{t("complaints.filters.allAssessments")}</option>
          <option value="likely">{t("complaints.verdicts.likely")}</option>
          <option value="unlikely">{t("complaints.verdicts.unlikely")}</option>
          <option value="unclear">{t("complaints.verdicts.unclear")}</option>
          <option value="none">{t("complaints.filters.noAssessment")}</option>
        </select>
      </div>

      <div className="overflow-hidden rounded-xl border border-border bg-surface shadow-sm">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("complaints.loadFailed")}
          />
        ) : (data?.payload.length ?? 0) === 0 ? (
          <p className="flex flex-col items-center gap-2 p-8 text-center text-sm text-fg-muted">
            <MessageSquareWarning className="h-5 w-5" aria-hidden />
            {t("complaints.empty")}
          </p>
        ) : (
          <ComplaintRows accountId={accountId} complaints={data?.payload ?? []} />
        )}
      </div>

      {pages > 1 ? (
        <div className="flex items-center justify-end gap-2 text-sm text-fg-muted">
          <span>{t("complaints.page", { page, pages })}</span>
          <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            {t("complaints.previous")}
          </Button>
          <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            {t("complaints.next")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function ComplaintRows({ accountId, complaints }: { accountId: string; complaints: Complaint[] }) {
  const intlTag = useIntlTag();
  return (
    <ul className="divide-y divide-glass">
      {complaints.map((c) => (
        <li key={c.id}>
          <Link
            href={`/accounts/${accountId}/complaints/${c.id}`}
            className="flex w-full flex-wrap items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon sm:flex-nowrap"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-fg-muted">
              <ViaIcon via={c.via} />
            </span>
            <span className="w-16 shrink-0 font-numeric text-xs tabular-nums text-fg-muted">{c.code}</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium text-fg">{c.subject}</span>
              <span className="block truncate text-xs text-fg-muted">
                {[
                  c.claimed_name,
                  c.inbox_name,
                  new Date(c.created_at).toLocaleString(intlTag, { dateStyle: "short", timeStyle: "short" }),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </span>
            <span className="flex w-full flex-wrap items-center gap-1.5 pl-11 sm:w-auto sm:shrink-0 sm:pl-0">
              <IdentityBadge complaint={c} />
              {c.assessment ? <VerdictBadge verdict={c.assessment} /> : null}
              <ComplaintStatusBadge status={c.status} />
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
