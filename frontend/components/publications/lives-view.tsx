"use client";

import { Plus, Radio } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { type LiveState, useLives } from "@/lib/api/lives";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { usePublicationChannels } from "@/lib/api/publications";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { LiveForm } from "./live-form";

const STATE_STYLES: Record<LiveState, string> = {
  scheduled: "bg-info/10 text-info",
  live: "bg-danger/10 text-danger",
  ended: "bg-surface-2 text-fg-muted",
  canceled: "bg-surface-2 text-fg-muted",
};

export function LiveStateBadge({ state }: { state: LiveState }) {
  const t = useT();
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center rounded-pill px-2 py-0.5 text-[11px] font-medium leading-tight",
        STATE_STYLES[state],
      )}
    >
      {t(`lives.state.${state}`)}
    </span>
  );
}

export function useLiveDate(): (iso: string) => string {
  const intlTag = useIntlTag();
  return (iso) =>
    new Date(iso).toLocaleString(intlTag, { dateStyle: "medium", timeStyle: "short" });
}

/** The account's lives on YouTube, and the form to schedule one. */
export function LivesView({ accountId }: { accountId: string }) {
  const t = useT();
  const router = useRouter();
  const date = useLiveDate();
  const isAdmin = useIsAccountAdmin(accountId);
  const [creating, setCreating] = useState(false);
  const [warning, setWarning] = useState<string | null>(null);
  const lives = useLives(accountId);
  const channelsQuery = usePublicationChannels(accountId);
  const channels = (channelsQuery.data ?? []).filter(
    (c) => c.network === "youtube" && c.status === "active",
  );
  const rows = lives.data ?? [];
  const calendar = `/accounts/${accountId}/publications`;

  return (
    <div className="space-y-4">
      <PageHeader
        title={t("lives.pageTitle")}
        actions={
          isAdmin && channels.length > 0 && !creating ? (
            <Button size="sm" onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              {t("lives.new")}
            </Button>
          ) : null
        }
      />
      <p className="max-w-prose text-sm text-fg-muted">{t("lives.intro")}</p>

      {channelsQuery.isSuccess && channels.length === 0 ? (
        <p className="rounded-md border border-glass bg-surface p-5 text-sm text-fg">
          {t("lives.noChannel")}{" "}
          <Link href={calendar} className="text-lit underline">
            {t("lives.goToChannels")}
          </Link>
        </p>
      ) : null}

      {creating ? (
        <LiveForm
          accountId={accountId}
          channels={channels}
          onCancel={() => setCreating(false)}
          onDone={(live, problem) => {
            setCreating(false);
            // Scheduled either way; with a problem, stay where it is told.
            if (problem) setWarning(problem);
            else router.push(`${calendar}/lives/${live.id}`);
          }}
        />
      ) : null}

      {warning ? (
        <p role="status" className="text-sm text-warning">
          {t("lives.thumbnailWarning")} {warning}
        </p>
      ) : null}

      {lives.isLoading ? (
        <p className="py-10 text-center text-sm text-fg-muted">{t("common.loading")}</p>
      ) : lives.isError ? (
        <ErrorState
          message={t("lives.loadFailed")}
          onRetry={() => void lives.refetch()}
          retrying={lives.isFetching}
        />
      ) : rows.length === 0 ? (
        creating || channels.length === 0 ? null : (
          <div className="flex flex-col items-center gap-3 rounded-md border border-glass bg-surface px-4 py-14 text-center">
            <Radio className="h-7 w-7 text-fg-muted" aria-hidden />
            <p className="text-sm text-fg-muted">{t("lives.empty")}</p>
          </div>
        )
      ) : (
        <ul className="divide-y divide-glass rounded-md border border-glass bg-surface">
          {rows.map((live) => (
            <li key={live.id}>
              <Link
                href={`${calendar}/lives/${live.id}`}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
              >
                <span className="min-w-0 flex-1 basis-48 truncate text-sm font-medium text-fg">
                  {live.title}
                </span>
                <span className="text-xs text-fg-muted">
                  {date(live.started_at ?? live.scheduled_for)}
                </span>
                <LiveStateBadge state={live.state} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
