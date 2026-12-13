"use client";

import { CircleCheck } from "lucide-react";

import { Instagram } from "@/components/ui/brand-icons";
import { type Inbox, useChannelSettings } from "@/lib/api/instagram";
import { useT } from "@/lib/i18n/provider";

/** One connected Instagram channel + its capabilities (login type). */
export function ConnectedChannelCard({
  accountId,
  inbox,
}: {
  accountId: string;
  inbox: Inbox;
}) {
  const t = useT();
  const settings = useChannelSettings(accountId, inbox.channel_id);

  // No settings row (404) = legacy Phase-5e channel → treat as Facebook.
  const loginType = settings.data?.login_type ?? "facebook";
  const canDelete = settings.data?.can_delete_media ?? true;

  return (
    <div className="flex items-center gap-3 rounded-lg border border-border bg-surface p-4">
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/10 text-primary">
        <Instagram className="h-5 w-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-fg">{inbox.name}</p>
        <p className="text-xs text-fg-muted">
          {loginType === "instagram" ? "Instagram Login" : "Facebook Login"}
          {/* Meta's Instagram Login API has no delete: say where it's done. */}
          {canDelete ? null : ` · ${t("instagram.connect.deleteInApp")}`}
        </p>
      </div>
      <span className="flex items-center gap-1 rounded-full bg-success/10 px-2 py-0.5 text-xs text-success">
        <CircleCheck className="h-3 w-3" aria-hidden />
        {t("instagram.connect.connected")}
      </span>
    </div>
  );
}
