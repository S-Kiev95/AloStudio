"use client";

import { ErrorState } from "@/components/ui/error-state";
import { useFlow } from "@/lib/api/flows";
import { useT } from "@/lib/i18n/provider";

import { FlowEditor } from "./flow-editor";

export function FlowView({ accountId, flowId }: { accountId: string; flowId: number }) {
  const t = useT();
  const flow = useFlow(accountId, flowId);

  if (flow.isError) return <ErrorState message={t("flows.loadFailed")} />;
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
