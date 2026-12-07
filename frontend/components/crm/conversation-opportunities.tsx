"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { type Opportunity, useOpportunities, usePipelines } from "@/lib/api/crm";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { formatMoney } from "./money";
import { OpportunityDialog } from "./opportunity-dialog";
import { stageLabel } from "./stage-label";

/** The contact's opportunities in the inbox's side panel (F11), with a
 *  shortcut to open one for this conversation: the contact and the
 *  conversation come already filled in. Open ones first; the ones opened
 *  from this conversation are marked. */
export function ConversationOpportunities({
  accountId,
  contact,
  conversationDisplayId,
}: {
  accountId: string;
  contact: { id: number; name: string | null };
  conversationDisplayId: number;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  const pipelines = usePipelines(accountId);
  const { data, isLoading } = useOpportunities(accountId, { contact_id: contact.id });
  const [editing, setEditing] = useState<Opportunity | null>(null);
  const [creating, setCreating] = useState(false);

  const stages = new Map(
    (pipelines.data ?? []).flatMap((p) => p.stages.map((s) => [s.id, s] as const)),
  );
  const isOpen = (o: Opportunity) => stages.get(o.stage_id)?.kind === "open";
  const rows = [...(data ?? [])].sort((a, b) => Number(isOpen(b)) - Number(isOpen(a)));
  const pipeline =
    pipelines.data?.find((p) => p.id === editing?.pipeline_id) ?? pipelines.data?.[0];

  return (
    <div className="border-t border-glass pt-4">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <h3 className="text-[11px] font-medium uppercase tracking-wide text-fg-muted">
          {t("opportunities.pageTitle")}
        </h3>
        <button
          type="button"
          onClick={() => setCreating(true)}
          disabled={!pipelines.data}
          className="inline-flex items-center gap-1 rounded-control px-1.5 py-0.5 text-xs text-info hover:bg-hover-glass disabled:opacity-50"
        >
          <Plus className="h-3 w-3" aria-hidden />
          {t("opportunities.fromConversation")}
        </button>
      </div>
      {isLoading ? (
        <p className="text-xs text-fg-muted">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="text-xs text-fg-muted">{t("opportunities.noneForContact")}</p>
      ) : (
        <ul className="space-y-1.5">
          {rows.slice(0, 5).map((o) => {
            const stage = stages.get(o.stage_id);
            return (
              <li key={o.id}>
                <button
                  type="button"
                  onClick={() => setEditing(o)}
                  className="w-full rounded-md border border-glass bg-surface-2 p-2 text-left text-xs hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium text-fg">{o.title}</span>
                    {o.value != null ? (
                      <span className="shrink-0 font-numeric tabular-nums text-fg">
                        {formatMoney(o.value, o.currency, intlTag)}
                      </span>
                    ) : null}
                  </span>
                  <span className="mt-0.5 flex items-center gap-1.5 text-fg-muted">
                    {stage ? (
                      <span
                        className={cn(
                          stage.kind === "won" && "text-success",
                          stage.kind === "lost" && "line-through",
                        )}
                      >
                        {stageLabel(t, stage)}
                      </span>
                    ) : null}
                    {o.conversation_display_id === conversationDisplayId ? (
                      <span>· {t("opportunities.thisConversation")}</span>
                    ) : null}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {pipeline ? (
        <OpportunityDialog
          accountId={accountId}
          pipeline={pipeline}
          open={creating || editing !== null}
          initial={editing}
          presetContact={contact}
          presetConversation={conversationDisplayId}
          onClose={() => {
            setCreating(false);
            setEditing(null);
          }}
        />
      ) : null}
    </div>
  );
}
