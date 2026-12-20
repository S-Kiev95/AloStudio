"use client";

import { MessageSquare, Phone } from "lucide-react";

import type {
  Complaint,
  ComplaintIdentity,
  ComplaintStatus,
  ComplaintVerdict,
  ComplaintVia,
} from "@/lib/api/complaints";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

const CHIP = "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium";

const STATUS_STYLES: Record<ComplaintStatus, string> = {
  new: "bg-warning/10 text-warning",
  in_review: "bg-info/10 text-info",
  resolved: "bg-success/10 text-success",
  not_pertinent: "bg-surface-2 text-fg-muted",
  rejected_identity: "bg-danger/10 text-danger",
};

export function ComplaintStatusBadge({ status }: { status: ComplaintStatus }) {
  const t = useT();
  return <span className={cn(CHIP, STATUS_STYLES[status])}>{t(`complaints.statuses.${status}`)}</span>;
}

const IDENTITY_STYLES: Record<ComplaintIdentity, string> = {
  match: "bg-success/10 text-success",
  mismatch: "bg-danger/10 text-danger",
  unknown: "bg-surface-2 text-fg-muted",
};

/** Who they said they are against their card (or unproved). */
export function IdentityBadge({ complaint }: { complaint: Pick<Complaint, "identity" | "identity_detail"> }) {
  const t = useT();
  if (complaint.identity_detail?.unproved) {
    return <span className={cn(CHIP, "bg-warning/10 text-warning")}>{t("complaints.identity.unproved")}</span>;
  }
  return (
    <span className={cn(CHIP, IDENTITY_STYLES[complaint.identity])}>
      {t(`complaints.identity.${complaint.identity}`)}
    </span>
  );
}

const VERDICT_STYLES: Record<ComplaintVerdict, string> = {
  likely: "bg-success/10 text-success",
  unlikely: "bg-danger/10 text-danger",
  unclear: "bg-warning/10 text-warning",
};

export function VerdictBadge({ verdict }: { verdict: ComplaintVerdict }) {
  const t = useT();
  return <span className={cn(CHIP, VERDICT_STYLES[verdict])}>{t(`complaints.verdicts.${verdict}`)}</span>;
}

export function ViaIcon({ via, className }: { via: ComplaintVia; className?: string }) {
  const t = useT();
  const Icon = via === "call" ? Phone : MessageSquare;
  return <Icon className={cn("h-4 w-4", className)} aria-label={t(`complaints.vias.${via}`)} />;
}
