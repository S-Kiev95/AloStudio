"use client";

import { Download, FileArchive, Trash2 } from "lucide-react";
import { useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import {
  type DataExport,
  type DataExportStatus,
  dataExportDownloadUrl,
  inProgress,
  useDataExports,
  useDeleteDataExport,
  useRequestDataExport,
} from "@/lib/api/data-exports";
import { ApiError } from "@/lib/api/errors";
import { formatBytes } from "@/lib/api/media";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

const STATUS: Record<DataExportStatus, { key: MessageKey; tone: string }> = {
  pending: { key: "settingsExport.status.pending", tone: "text-fg-muted border-glass" },
  processing: { key: "settingsExport.status.processing", tone: "text-info border-info/40" },
  ready: { key: "settingsExport.status.ready", tone: "text-success border-success/40" },
  failed: { key: "settingsExport.status.failed", tone: "text-danger border-danger/40" },
  expired: { key: "settingsExport.status.expired", tone: "text-fg-muted border-glass" },
};

/** Why one failed: the backend sends a code, worded here. */
const ERRORS: Record<string, MessageKey> = {
  too_big: "settingsExport.errors.too_big",
  stopped: "settingsExport.errors.stopped",
  failed: "settingsExport.errors.failed",
};

/** Ajustes → Exportar datos (F19, multitenant paso 5): an administrator
 *  takes a copy of all the account's data, a ZIP with a CSV per table and,
 *  when asked, the files. Reachable without a paid plan too: an account
 *  that stops paying keeps its data. */
export function DataExportView({ accountId }: { accountId: string }) {
  const t = useT();
  const isAdmin = useIsAccountAdmin(accountId);
  const list = useDataExports(accountId, { enabled: isAdmin });
  const request = useRequestDataExport(accountId);
  const [includeFiles, setIncludeFiles] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const exports = list.data?.exports ?? [];
  const busy = exports.some(inProgress);
  const perDay = list.data?.per_day ?? 3;

  async function ask() {
    setProblem(null);
    try {
      await request.mutateAsync({ include_files: includeFiles });
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setProblem(
        status === 409
          ? t("settingsExport.busy")
          : status === 429
            ? t("settingsExport.tooMany", { count: perDay })
            : t("settingsExport.requestFailed"),
      );
    }
  }

  return (
    <div className="max-w-3xl space-y-4">
      <div className="space-y-1">
        <h2 className="text-xl font-medium text-fg">{t("settings.items.data_export")}</h2>
        <p className="text-sm text-fg-muted">{t("settingsExport.intro")}</p>
      </div>

      {!isAdmin ? (
        <p className="text-sm text-fg-muted">{t("settingsExport.adminOnly")}</p>
      ) : (
        <>
          <section className="glass-card space-y-3 rounded-md p-4">
            <ul className="list-disc space-y-1 pl-5 text-sm text-fg-muted">
              <li>{t("settingsExport.whatTables")}</li>
              <li>{t("settingsExport.whatNot")}</li>
              <li>
                {t("settingsExport.whatKept", { days: list.data?.kept_days ?? 7, count: perDay })}
              </li>
            </ul>
            <label className="flex items-center gap-2 text-sm text-fg">
              <input
                type="checkbox"
                checked={includeFiles}
                onChange={(e) => setIncludeFiles(e.target.checked)}
                className="h-4 w-4 rounded border-glass accent-neon focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              {t("settingsExport.includeFiles")}
            </label>
            <p className="text-xs text-fg-muted">{t("settingsExport.includeFilesHint")}</p>
            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={() => void ask()} loading={request.isPending} disabled={busy}>
                <FileArchive className="h-4 w-4" aria-hidden />
                {t("settingsExport.request")}
              </Button>
              {busy ? (
                <p role="status" className="text-sm text-fg-muted">
                  {t("settingsExport.preparing")}
                </p>
              ) : null}
            </div>
            {problem ? (
              <p role="alert" className="text-sm text-danger">
                {problem}
              </p>
            ) : null}
          </section>

          <div className="glass-card overflow-hidden rounded-md">
            {list.isLoading ? (
              <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
            ) : list.isError ? (
              <ErrorState
                bare
                className="items-center p-8 text-center"
                message={t("settingsExport.loadFailed")}
              />
            ) : exports.length === 0 ? (
              <p className="p-8 text-center text-sm text-fg-muted">{t("settingsExport.empty")}</p>
            ) : (
              <ul aria-label={t("settingsExport.history")} className="divide-y divide-glass">
                {exports.map((item) => (
                  <ExportRow key={item.id} accountId={accountId} item={item} />
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function ExportRow({ accountId, item }: { accountId: string; item: DataExport }) {
  const t = useT();
  const intlTag = useIntlTag();
  const confirm = useConfirm();
  const remove = useDeleteDataExport(accountId);
  const [problem, setProblem] = useState<string | null>(null);
  const status = STATUS[item.status] ?? STATUS.failed;

  const when = (unix: number | null) =>
    unix ? new Date(unix * 1000).toLocaleString(intlTag, { dateStyle: "medium", timeStyle: "short" }) : "";

  async function destroy() {
    if (
      !(await confirm({
        message: t("settingsExport.deleteConfirm"),
        destructive: true,
        confirmLabel: t("settingsExport.deleteNow"),
      }))
    ) {
      return;
    }
    setProblem(null);
    try {
      await remove.mutateAsync(item.id);
    } catch {
      setProblem(t("actions.deleteFailed"));
    }
  }

  const details = [
    t(item.include_files ? "settingsExport.withFiles" : "settingsExport.withoutFiles"),
    item.available && item.size_bytes != null ? formatBytes(item.size_bytes) : null,
    item.requested_by_name ? t("settingsExport.by", { name: item.requested_by_name }) : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <li className="flex flex-wrap items-start gap-3 px-4 py-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-focused text-lit">
        <FileArchive className="h-4 w-4" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 space-y-1">
        <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-fg">
          <span className="font-numeric tabular-nums">{when(item.created_at)}</span>
          <span className={cn("rounded-pill border px-2 py-0.5 text-[11px] font-medium", status.tone)}>
            {t(status.key)}
          </span>
        </p>
        <p className="text-xs text-fg-muted">{details}</p>
        {item.available && item.expires_at ? (
          <p className="text-xs text-fg-muted">
            {t("settingsExport.availableUntil", { date: when(item.expires_at) })}
          </p>
        ) : null}
        {item.available && item.missing_files > 0 ? (
          <p className="text-xs text-warning">
            {t("settingsExport.missingFiles", { count: item.missing_files })}
          </p>
        ) : null}
        {item.status === "failed" ? (
          <p role="alert" className="text-xs text-danger">
            {t(ERRORS[item.error ?? ""] ?? "settingsExport.errors.failed")}
          </p>
        ) : null}
        {problem ? (
          <p role="alert" className="text-xs text-danger">
            {problem}
          </p>
        ) : null}
      </div>
      {item.available ? (
        <div className="flex gap-1">
          <a
            href={dataExportDownloadUrl(accountId, item.id)}
            download
            className={buttonVariants({ variant: "simple", size: "sm" })}
          >
            <Download className="h-4 w-4" aria-hidden />
            {t("settingsExport.download")}
          </a>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void destroy()}
            disabled={remove.isPending}
            aria-label={t("settingsExport.deleteNow")}
            title={t("settingsExport.deleteNow")}
          >
            <Trash2 className="h-4 w-4" aria-hidden />
          </Button>
        </div>
      ) : null}
    </li>
  );
}
