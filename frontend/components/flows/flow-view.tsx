"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/ui/error-state";
import { useFlow } from "@/lib/api/flows";
import { useT } from "@/lib/i18n/provider";

import { forbidden } from "./describe";
import { FlowEditor } from "./flow-editor";

export function FlowView({ accountId, flowId }: { accountId: string; flowId: number }) {
  const t = useT();
  const flow = useFlow(accountId, flowId);

  if (flow.isError) {
    return (
      <div className="space-y-4">
        <Link
          href={`/accounts/${accountId}/flows`}
          className="inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
          {t("flows.title")}
        </Link>
        {forbidden(flow.error) ? (
          <p className="text-sm text-fg-muted">{t("flows.adminOnly")}</p>
        ) : (
          <ErrorState message={t("flows.loadFailed")} />
        )}
      </div>
    );
  }
  if (!flow.isSuccess) return <p className="text-sm text-fg-muted">{t("common.loading")}</p>;
  return (
    <FlowEditor
      // Read again, it starts over with what somebody else left.
      key={flow.dataUpdatedAt}
      accountId={accountId}
      flow={flow.data}
      onReload={() => void flow.refetch()}
    />
  );
}
