"use client";

import { ChevronRight, Puzzle } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/ui/error-state";
import { type IntegrationApp, useIntegrationApps } from "@/lib/api/integrations";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n/provider";

import { GmailMcpCard } from "./gmail-mcp-card";

export function IntegrationsView({ accountId }: { accountId: string }) {
  const t = useT();
  const { data, isLoading, isError } = useIntegrationApps(accountId);

  return (
    <div className="max-w-3xl space-y-4">
      <h2 className="text-xl font-medium text-fg">{t("settings.items.integrations")}</h2>

      <GmailMcpCard accountId={accountId} />

      <div className="glass-card overflow-hidden rounded-md">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("settingsIntegrations.listLoadFailed")}
          />
        ) : (data?.length ?? 0) === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {t("settingsIntegrations.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {data?.map((app) => (
              <AppRow key={app.id} accountId={accountId} app={app} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function AppRow({
  accountId,
  app,
}: {
  accountId: string;
  app: IntegrationApp;
}) {
  const t = useT();
  const connected = app.hooks.length > 0;
  return (
    <li>
      <Link
        href={`/accounts/${accountId}/settings/integrations/${app.id}`}
        className="flex items-center gap-3 px-4 py-3 transition-colors hover:bg-hover-glass focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
      >
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-focused text-lit">
          <Puzzle className="h-4 w-4" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-fg">{app.name}</p>
          <p className="truncate text-xs text-fg-muted">
            {app.short_description || app.description}
          </p>
        </div>
        <span
          className={cn(
            "rounded-sm px-2 py-0.5 text-xs font-medium",
            connected
              ? "bg-success/10 text-success"
              : app.enabled
                ? "bg-surface-2 text-fg-muted"
                : "bg-warning/10 text-warning",
          )}
        >
          {connected
            ? t(
                app.hooks.length === 1
                  ? "settingsIntegrations.connectedOne"
                  : "settingsIntegrations.connectedMany",
                { count: app.hooks.length },
              )
            : app.enabled
              ? t("settingsIntegrations.available")
              : t("campaigns.inactive")}
        </span>
        <ChevronRight className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
      </Link>
    </li>
  );
}
