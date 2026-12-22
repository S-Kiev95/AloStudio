"use client";

import { FileText, Plus } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { selectClassName } from "@/components/ui/select";
import { type Quote, type QuoteStatus, useQuotes } from "@/lib/api/crm";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { formatMoney } from "./money";
import { QuoteDialog } from "./quote-dialog";

const STATUSES: QuoteStatus[] = ["draft", "sent", "accepted", "rejected"];

export function QuoteStatusBadge({ status }: { status: QuoteStatus }) {
  const t = useT();
  return (
    <span
      className={cn(
        "rounded-full border border-glass px-2 py-0.5 text-[11px]",
        status === "accepted" && "border-success/40 text-success",
        status === "sent" && "border-info/40 text-info",
        status === "rejected" && "text-fg-muted line-through",
        status === "draft" && "text-fg-muted",
      )}
    >
      {t(`quotes.statuses.${status}`)}
    </span>
  );
}

/** The quotes as rows; a click opens one. */
export function QuoteRows({
  quotes,
  onOpen,
}: {
  quotes: Quote[];
  onOpen: (q: Quote) => void;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  return (
    <ul className="divide-y divide-glass">
      {quotes.map((q) => (
        <li key={q.id}>
          <button
            type="button"
            onClick={() => onOpen(q)}
            className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
          >
            <span className="w-14 shrink-0 font-numeric text-xs tabular-nums text-fg-muted">
              {t("quotes.number", { number: q.number })}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium text-fg">
                {q.title}
              </span>
              {q.contact?.name || q.opportunity ? (
                <span className="block truncate text-xs text-fg-muted">
                  {[q.contact?.name, q.opportunity?.title]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              ) : null}
            </span>
            <QuoteStatusBadge status={q.status} />
            <span className="w-28 shrink-0 text-right font-numeric text-sm tabular-nums text-fg">
              {formatMoney(q.total, q.currency, intlTag)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** CRM → Presupuestos. */
export function QuotesView({ accountId }: { accountId: string }) {
  const t = useT();
  const [status, setStatus] = useState<QuoteStatus | "">("");
  const [editing, setEditing] = useState<Quote | null>(null);
  const [creating, setCreating] = useState(false);
  const { data, isLoading, isError } = useQuotes(
    accountId,
    status ? { status } : {},
  );

  return (
    <div className="space-y-4">
      <PageHeader
        title={t("quotes.pageTitle")}
        actions={
          <Button size="sm" onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden />
            {t("quotes.new")}
          </Button>
        }
      />

      <select
        aria-label={t("quotes.status")}
        value={status}
        onChange={(e) => setStatus(e.target.value as QuoteStatus | "")}
        className={cn(selectClassName(), "w-56")}
      >
        <option value="">{t("quotes.allStatuses")}</option>
        {STATUSES.map((s) => (
          <option key={s} value={s}>
            {t(`quotes.statuses.${s}`)}
          </option>
        ))}
      </select>

      <div className="overflow-hidden rounded-md border border-glass bg-surface">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {t("common.loading")}
          </p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("quotes.loadFailed")}
          />
        ) : (data?.length ?? 0) === 0 ? (
          <p className="flex flex-col items-center gap-2 p-8 text-center text-sm text-fg-muted">
            <FileText className="h-5 w-5" aria-hidden />
            {t("quotes.empty")}
          </p>
        ) : (
          <QuoteRows quotes={data ?? []} onOpen={setEditing} />
        )}
      </div>

      <QuoteDialog
        accountId={accountId}
        open={creating || editing !== null}
        initial={editing}
        onClose={() => {
          setCreating(false);
          setEditing(null);
        }}
      />
    </div>
  );
}
