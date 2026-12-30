"use client";

import type { FlowStatus } from "@/lib/api/flows";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

const LOOK: Record<FlowStatus, string> = {
  active: "bg-success/10 text-success",
  paused: "bg-warning/10 text-warning",
  draft: "bg-surface-2 text-fg-muted",
};

export function FlowStatusChip({ status }: { status: FlowStatus }) {
  const t = useT();
  return (
    <span className={cn("shrink-0 rounded-sm px-2 py-0.5 text-xs font-medium", LOOK[status])}>
      {t(`flows.status.${status}`)}
    </span>
  );
}
