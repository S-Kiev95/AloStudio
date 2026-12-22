"use client";

import { ChevronLeft, ChevronRight, Compass, Mail, Phone, Plus, Search, SlidersHorizontal, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { useOriginSummary } from "@/components/crm/contact-origin-card";
import { PageHeader } from "@/components/shell/page-header";
import { Avatar } from "@/components/ui/avatar";
import { buttonVariants } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import {
  type Contact,
  useContactCompanies,
  useContacts,
  useDeleteContact,
  useFilterContacts,
  useSearchContacts,
} from "@/lib/api/contacts";
import type { FilterCondition } from "@/lib/api/conversations";
import {
  type CustomView,
  useCreateCustomView,
  useCustomViews,
  useDeleteCustomView,
} from "@/lib/api/custom-views";
import { cn } from "@/lib/utils";

import { useLifecycleReport } from "@/lib/api/lifecycle";

import { ContactFilters } from "./contact-filters";
import { useT } from "@/lib/i18n/provider";
import { pushErrorToast } from "@/components/shell/live-toasts";
import { useConfirm } from "@/components/ui/confirm-dialog";

const PAGE_SIZE = 15; // mirrors backend RESULTS_PER_PAGE

export function ContactsView({ accountId }: { accountId: string }) {
  const t = useT();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [company, setCompany] = useState<string | null>(null);
  const [stage, setStage] = useState<string | null>(null);
  const [optedOut, setOptedOut] = useState(false);
  const [filters, setFilters] = useState<FilterCondition[]>([]);
  const [filterMatch, setFilterMatch] = useState<"AND" | "OR">("AND");
  const [showFilters, setShowFilters] = useState(false);

  const trimmed = q.trim();
  const searching = trimmed.length > 0;
  const filtering = !searching && filters.length > 0;

  const companies = useContactCompanies(accountId);
  const segments = useCustomViews(accountId, "contact");
  const createSegment = useCreateCustomView(accountId);
  const deleteSegment = useDeleteCustomView(accountId);
  const confirm = useConfirm();

  async function removeSegment(segment: CustomView) {
    if (!(await confirm(t("contacts.deleteSegmentConfirm", { name: segment.name }))))
      return;
    try {
      await deleteSegment.mutateAsync(segment.id);
    } catch {
      pushErrorToast(t("actions.deleteFailed"), segment.name);
    }
  }

  // Priority: search > advanced filter > company/index — one at a time.
  const indexQ = useContacts(
    accountId,
    page,
    company ?? undefined,
    stage ?? undefined,
    optedOut,
  );
  const stages = useLifecycleReport(accountId, 30);
  const searchQ = useSearchContacts(accountId, trimmed, page);
  const filterQ = useFilterContacts(accountId, filters, page);
  const active = searching ? searchQ : filtering ? filterQ : indexQ;

  function applyFilters(conds: FilterCondition[], match: "AND" | "OR") {
    setFilters(conds);
    setFilterMatch(match);
    setQ("");
    setCompany(null);
    setStage(null);
    setOptedOut(false);
    setPage(1);
    setShowFilters(false);
  }
  function clearFilters() {
    setFilters([]);
    setPage(1);
  }
  async function saveSegment(
    name: string,
    conds: FilterCondition[],
    match: "AND" | "OR",
  ) {
    await createSegment.mutateAsync({
      name,
      filter_type: "contact",
      query: { payload: conds },
    });
    applyFilters(conds, match);
  }
  function applySegment(view: CustomView) {
    const conds = view.query?.payload ?? [];
    const match = (conds[0]?.query_operator as "AND" | "OR") ?? "AND";
    applyFilters(conds, match);
  }

  const data = active.data;
  const items: Contact[] = data?.payload ?? [];
  const total = data?.meta?.count ?? 0;

  const hasMore = searching
    ? Boolean((data as { meta?: { has_more?: boolean } })?.meta?.has_more)
    : page * PAGE_SIZE < total;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <PageHeader
        title={t("contacts.title")}
        actions={
          <Link
            href={`/accounts/${accountId}/contacts/new`}
            className={buttonVariants({ size: "sm" })}
          >
            <Plus className="h-4 w-4" aria-hidden />
            {t("contacts.new")}
          </Link>
        }
      />

      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted"
            aria-hidden
          />
          <Input
            aria-label={t("contacts.searchLabel")}
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setCompany(null);
              setFilters([]);
              setPage(1);
            }}
            placeholder={t("contacts.searchPlaceholder")}
            className="pl-9"
          />
        </div>
        <button
          type="button"
          onClick={() => setShowFilters((s) => !s)}
          aria-pressed={showFilters}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-control border border-glass px-3 text-sm font-medium transition-colors",
            "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
            showFilters || filtering
              ? "bg-focused text-lit"
              : "bg-field text-fg-muted hover:bg-hover-glass hover:text-fg",
          )}
        >
          <SlidersHorizontal className="h-4 w-4" aria-hidden />
          {t("conversations.list.filters")}
        </button>
      </div>

      {showFilters ? (
        <ContactFilters
          initial={filters}
          initialMatch={filterMatch}
          onApply={applyFilters}
          onClear={() => {
            clearFilters();
            setShowFilters(false);
          }}
          onCancel={() => setShowFilters(false)}
          onSaveSegment={saveSegment}
        />
      ) : null}

      {!searching && (segments.data?.length ?? 0) > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-fg-muted">{t("contacts.segments")}</span>
          {segments.data?.map((seg) => (
            <span
              key={seg.id}
              className="inline-flex items-center rounded-pill border border-glass bg-field text-xs"
            >
              <button
                type="button"
                onClick={() => applySegment(seg)}
                className="rounded-l-pill px-2.5 py-0.5 font-medium text-fg hover:bg-hover-glass max-sm:min-h-8"
              >
                {seg.name}
              </button>
              <button
                type="button"
                aria-label={t("contacts.deleteSegment", { name: seg.name })}
                onClick={() => void removeSegment(seg)}
                className="rounded-r-pill py-0.5 pl-1 pr-2 text-fg-muted hover:text-danger max-sm:min-h-8 max-sm:px-2.5"
              >
                <X className="h-3 w-3" aria-hidden />
              </button>
            </span>
          ))}
        </div>
      ) : null}

      {!searching && !filtering ? (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-pressed={optedOut}
            onClick={() => {
              setOptedOut((v) => !v);
              setPage(1);
            }}
            className={cn(
              "inline-flex items-center gap-1 rounded-pill border px-2.5 py-0.5 text-xs transition-colors max-sm:min-h-8",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
              optedOut
                ? "border-neon bg-focused font-medium text-lit"
                : "border-glass bg-field text-fg-muted hover:bg-hover-glass",
            )}
          >
            {t("contacts.optedOutFilter")}
            {optedOut ? <X className="h-3 w-3" aria-hidden /> : null}
          </button>
        </div>
      ) : null}

      {!searching && !filtering && stages.data?.enabled ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-fg-muted">{t("lifecycle.stages")}</span>
          {stages.data.stages.map((s) => {
            const on = stage === s.key;
            return (
              <button
                key={s.key}
                type="button"
                aria-pressed={on}
                onClick={() => {
                  setStage(on ? null : s.key);
                  setPage(1);
                }}
                className={cn(
                  "inline-flex items-center gap-1 rounded-pill border px-2.5 py-0.5 text-xs transition-colors max-sm:min-h-8",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
                  on
                    ? "border-neon bg-focused font-medium text-lit"
                    : "border-glass bg-field text-fg-muted hover:bg-hover-glass",
                )}
              >
                {s.name}
                <span className="font-numeric tabular-nums text-fg-muted">{s.count}</span>
                {on ? <X className="h-3 w-3" aria-hidden /> : null}
              </button>
            );
          })}
        </div>
      ) : null}

      {!searching && !filtering && (companies.data?.length ?? 0) > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-fg-muted">{t("contacts.companies")}</span>
          {companies.data?.map((co) => {
            const on = company === co.name;
            return (
              <button
                key={co.name}
                type="button"
                aria-pressed={on}
                onClick={() => {
                  setCompany(on ? null : co.name);
                  setPage(1);
                }}
                className={cn(
                  "inline-flex items-center gap-1 rounded-pill border px-2.5 py-0.5 text-xs transition-colors max-sm:min-h-8",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
                  on
                    ? "border-neon bg-focused font-medium text-lit"
                    : "border-glass bg-field text-fg-muted hover:bg-hover-glass",
                )}
              >
                {co.name}
                <span className="font-numeric tabular-nums text-fg-muted">
                  {co.count}
                </span>
                {on ? <X className="h-3 w-3" aria-hidden /> : null}
              </button>
            );
          })}
        </div>
      ) : null}

      <div className="glass-card overflow-hidden rounded-md">
        {active.isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : active.isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("contacts.loadFailed")}
          />
        ) : items.length === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {searching
              ? t("contacts.noResults", { query: trimmed })
              : filtering
                ? t("contacts.noMatches")
                : company
                  ? t("contacts.noneInCompany", { company })
                  : stage
                    ? t("contacts.noneInStage")
                    : optedOut
                      ? t("contacts.noneOptedOut")
                      : t("contacts.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {items.map((c) => (
              <ContactRow key={c.id} accountId={accountId} contact={c} />
            ))}
          </ul>
        )}
      </div>

      {/* Pagination */}
      {items.length > 0 ? (
        <div className="flex items-center justify-between font-numeric text-sm tabular-nums text-fg-muted">
          <span>
            {searching
              ? t("actions.page", { n: page })
              : t(total === 1 ? "contacts.pageOfOne" : "contacts.pageOfMany", {
                  n: page,
                  pages: totalPages,
                  count: total,
                })}
          </span>
          <div className="flex gap-1">
            <button
              type="button"
              aria-label={t("contacts.prevPage")}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1 || active.isFetching}
              className="rounded-md border border-glass bg-field p-1.5 text-fg-muted hover:bg-hover-glass hover:text-fg disabled:opacity-50"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden />
            </button>
            <button
              type="button"
              aria-label={t("contacts.nextPage")}
              onClick={() => setPage((p) => p + 1)}
              disabled={!hasMore || active.isFetching}
              className="rounded-md border border-glass bg-field p-1.5 text-fg-muted hover:bg-hover-glass hover:text-fg disabled:opacity-50"
            >
              <ChevronRight className="h-4 w-4" aria-hidden />
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function ContactRow({
  accountId,
  contact,
}: {
  accountId: string;
  contact: Contact;
}) {
  const confirm = useConfirm();
  const t = useT();
  const del = useDeleteContact(accountId);
  const [error, setError] = useState<string | null>(null);

  async function onDelete(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    const label = contact.name || contact.email || `#${contact.id}`;
    if (!(await confirm(t("contacts.deleteConfirm", { name: label })))) return;
    setError(null);
    try {
      await del.mutateAsync(contact.id);
    } catch (err) {
      setError(
        (err as { message?: string })?.message ?? t("actions.deleteFailed"),
      );
    }
  }

  const originSummary = useOriginSummary();
  const displayName =
    contact.name?.trim() ||
    contact.email?.trim() ||
    contact.phone_number?.trim() ||
    t("conversations.contact.fallbackName", { id: contact.id });

  return (
    <li className="flex items-center gap-1 pr-2 transition-colors hover:bg-hover-glass">
      <Link
        href={`/accounts/${accountId}/contacts/${contact.id}`}
        className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon"
      >
        <Avatar name={displayName} src={contact.thumbnail} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-fg">
            {displayName}
            {contact.blocked ? (
              <span className="ml-2 rounded-sm bg-danger/10 px-1.5 py-0.5 text-[10px] font-medium uppercase text-danger">
                {t("conversations.contact.blocked")}
              </span>
            ) : null}
            {contact.campaigns_opted_out_at != null ? (
              <span className="ml-2 rounded-sm border border-glass px-1.5 py-0.5 text-[10px] font-medium uppercase text-fg-muted">
                {t("contacts.optedOutBadge")}
              </span>
            ) : null}
          </p>
          <p className="flex flex-wrap items-center gap-3 text-xs text-fg-muted">
            {contact.email ? (
              <span className="flex items-center gap-1">
                <Mail className="h-3 w-3" aria-hidden />
                {contact.email}
              </span>
            ) : null}
            {contact.phone_number ? (
              <span className="flex items-center gap-1 font-numeric tabular-nums">
                <Phone className="h-3 w-3" aria-hidden />
                {contact.phone_number}
              </span>
            ) : null}
            {!contact.email && !contact.phone_number && contact.identifier
              ? `id ${contact.identifier}`
              : null}
            {contact.origin ? (
              <span className="flex items-center gap-1">
                <Compass className="h-3 w-3" aria-hidden />
                {originSummary(contact.origin)}
              </span>
            ) : null}
          </p>
          {error ? (
            <p role="alert" className="text-xs text-danger">
              {error}
            </p>
          ) : null}
        </div>
      </Link>
      <button
        type="button"
        aria-label={t("actions.delete")}
        title={t("actions.delete")}
        onClick={onDelete}
        disabled={del.isPending}
        className="rounded-md p-1.5 text-fg-muted hover:bg-hover-glass hover:text-danger disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
      >
        <Trash2 className="h-4 w-4" aria-hidden />
      </button>
      <ChevronRight className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
    </li>
  );
}
