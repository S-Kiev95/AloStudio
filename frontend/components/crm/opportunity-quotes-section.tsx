"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { createPortal } from "react-dom";

import { type Opportunity, type Quote, useQuotes } from "@/lib/api/crm";
import { useT } from "@/lib/i18n/provider";

import { QuoteDialog } from "./quote-dialog";
import { QuoteRows } from "./quotes-view";

/** The quotes of an opportunity, inside its dialog, with a shortcut to make
 *  one for it. */
export function OpportunityQuotesSection({
  accountId,
  opportunity,
}: {
  accountId: string;
  opportunity: Opportunity;
}) {
  const t = useT();
  const { data, isLoading } = useQuotes(accountId, {
    opportunity_id: opportunity.id,
  });
  const [editing, setEditing] = useState<Quote | null>(null);
  const [creating, setCreating] = useState(false);

  return (
    <section className="space-y-2 border-t border-glass pt-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-medium text-fg">{t("quotes.pageTitle")}</h3>
        <button
          type="button"
          onClick={() => setCreating(true)}
          className="inline-flex items-center gap-1 rounded-control px-1.5 py-0.5 text-xs text-info hover:bg-hover-glass"
        >
          <Plus className="h-3 w-3" aria-hidden />
          {t("quotes.new")}
        </button>
      </div>
      {isLoading ? (
        <p className="text-xs text-fg-muted">{t("common.loading")}</p>
      ) : (data?.length ?? 0) === 0 ? (
        <p className="text-xs text-fg-muted">
          {t("quotes.noneForOpportunity")}
        </p>
      ) : (
        <div className="overflow-hidden rounded-md border border-glass">
          <QuoteRows quotes={data ?? []} onOpen={setEditing} />
        </div>
      )}
      {/* Outside the opportunity's form: a form can't hold another. */}
      {typeof document === "undefined"
        ? null
        : createPortal(
            <QuoteDialog
              accountId={accountId}
              open={creating || editing !== null}
              initial={editing}
              opportunity={{
                id: opportunity.id,
                title: opportunity.title,
                contact: opportunity.contact
                  ? {
                      id: opportunity.contact.id,
                      name: opportunity.contact.name,
                    }
                  : null,
              }}
              onClose={() => {
                setCreating(false);
                setEditing(null);
              }}
            />,
            document.body,
          )}
    </section>
  );
}
