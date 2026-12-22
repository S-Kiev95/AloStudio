"use client";

import { ArrowLeft, Download, ExternalLink, Gift, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { RaffleForm } from "@/components/raffles/raffle-form";
import { WinnerCard } from "@/components/raffles/winner-card";
import { PageHeader } from "@/components/shell/page-header";
import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { useIsAccountAdmin } from "@/lib/api/profile";
import {
  type Raffle,
  raffleExportUrl,
  useDeleteRaffle,
  useDrawRaffle,
  useRaffle,
  useRaffles,
} from "@/lib/api/raffles";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";

function useWhen(): (iso: string) => string {
  const locale = useLocale();
  return (iso) =>
    new Date(iso).toLocaleString(INTL_TAGS[locale], { dateStyle: "medium", timeStyle: "short" });
}

function isClosed(raffle: Raffle): boolean {
  return new Date(raffle.closes_at).getTime() <= Date.now();
}

function statusText(raffle: Raffle, t: ReturnType<typeof useT>): string {
  if (raffle.status === "drawn") return t("raffles.statusDrawn");
  if (raffle.status === "drawing") return t("raffles.drawing");
  return isClosed(raffle) ? t("raffles.statusReady") : t("raffles.statusOpen");
}

/** Instagram raffles: create one, draw it after the close and tell the
 *  winner. Administrators only, like campaigns. */
export function RafflesView({ accountId }: { accountId: string }) {
  const t = useT();
  const when = useWhen();
  const isAdmin = useIsAccountAdmin(accountId);
  const { data, isLoading, isError } = useRaffles(accountId, isAdmin);
  const [openId, setOpenId] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);

  if (openId != null) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <RaffleDetailView accountId={accountId} raffleId={openId} onBack={() => setOpenId(null)} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link
        href={`/accounts/${accountId}/campaigns`}
        className={buttonVariants({ size: "sm", variant: "ghost" })}
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("nav.campaigns")}
      </Link>
      <PageHeader
        title={t("raffles.pageTitle")}
        actions={
          writing || !isAdmin ? null : (
            <Button type="button" size="sm" onClick={() => setWriting(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              {t("raffles.new")}
            </Button>
          )
        }
      />
      <p className="text-sm text-fg-muted">{t("raffles.intro")}</p>

      {writing ? (
        <div className="rounded-md border border-glass bg-surface p-4">
          <RaffleForm
            accountId={accountId}
            onCreated={() => setWriting(false)}
            onCancel={() => setWriting(false)}
          />
        </div>
      ) : null}

      <div className="overflow-hidden rounded-md border border-glass bg-surface">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("raffles.loadFailed")}
          />
        ) : (data ?? []).length === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {isAdmin ? t("raffles.empty") : t("raffles.adminOnly")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {(data ?? []).map((raffle) => (
              <li key={raffle.id}>
                <button
                  type="button"
                  onClick={() => setOpenId(raffle.id)}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-hover-glass"
                >
                  <Gift className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium text-fg">
                      {raffle.title}
                    </span>
                    <span className="block truncate text-xs text-fg-muted">
                      {raffle.prize} · {t("raffles.closes", { date: when(raffle.closes_at) })}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-fg-muted">{statusText(raffle, t)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function RaffleDetailView({
  accountId,
  raffleId,
  onBack,
}: {
  accountId: string;
  raffleId: number;
  onBack: () => void;
}) {
  const t = useT();
  const when = useWhen();
  const confirm = useConfirm();
  const { data, isLoading } = useRaffle(accountId, raffleId);
  const draw = useDrawRaffle(accountId, raffleId);
  const remove = useDeleteRaffle(accountId);
  const [error, setError] = useState<string | null>(null);

  async function onDraw() {
    const accepted = await confirm({
      message: t("raffles.drawConfirm"),
      confirmLabel: t("raffles.draw"),
      destructive: false,
    });
    if (!accepted) return;
    setError(null);
    try {
      await draw.mutateAsync();
    } catch (err) {
      setError((err as Error).message || t("raffles.drawError"));
    }
  }

  async function onDelete() {
    if (!data || !(await confirm(t("raffles.deleteConfirm", { title: data.title })))) return;
    setError(null);
    try {
      await remove.mutateAsync(raffleId);
      onBack();
    } catch (err) {
      setError((err as Error).message || t("raffles.deleteError"));
    }
  }

  const back = (
    <Button type="button" size="sm" variant="ghost" onClick={onBack}>
      <ArrowLeft className="h-4 w-4" aria-hidden />
      {t("raffles.back")}
    </Button>
  );
  if (!data) {
    return (
      <>
        {back}
        <p role={isLoading ? undefined : "alert"} className="text-sm text-fg-muted">
          {isLoading ? t("common.loading") : t("raffles.loadFailed")}
        </p>
      </>
    );
  }

  const shownError = error ?? data.error;
  return (
    <>
      {back}
      <PageHeader
        title={data.title}
        actions={
          <Button
            type="button"
            size="sm"
            variant="ghost"
            loading={remove.isPending}
            onClick={() => void onDelete()}
          >
            <Trash2 className="h-4 w-4" aria-hidden />
            {t("raffles.delete")}
          </Button>
        }
      />
      {shownError ? (
        <p role="alert" className="text-sm text-danger">
          {shownError}
        </p>
      ) : null}

      <section className="space-y-3 rounded-md border border-glass bg-surface p-4 text-sm">
        <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
          <Fact label={t("raffles.prize")} value={data.prize} />
          <Fact label={t("raffles.closesAt")} value={when(data.closes_at)} />
          <Fact label={t("raffles.winnersCount")} value={String(data.winners)} />
          {data.keyword ? <Fact label={t("raffles.keywordShort")} value={data.keyword} /> : null}
        </dl>
        {data.permalink ? (
          <a
            href={data.permalink}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 text-info hover:underline"
          >
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
            {t("raffles.seePost")}
          </a>
        ) : null}
        <details>
          <summary className="cursor-pointer text-fg-muted">{t("raffles.terms")}</summary>
          <p className="mt-2 whitespace-pre-wrap text-fg">{data.terms}</p>
        </details>
      </section>

      {data.status !== "drawn" ? (
        <section className="space-y-3 rounded-md border border-glass bg-surface p-4">
          <p className="text-sm text-fg-muted">
            {data.status === "drawing"
              ? t("raffles.drawing")
              : isClosed(data)
                ? t("raffles.readyHint")
                : t("raffles.openHint", { date: when(data.closes_at) })}
          </p>
          <Button
            type="button"
            size="sm"
            disabled={!isClosed(data)}
            loading={draw.isPending || data.status === "drawing"}
            onClick={() => void onDraw()}
          >
            <Gift className="h-4 w-4" aria-hidden />
            {t("raffles.draw")}
          </Button>
        </section>
      ) : (
        <>
          <section className="space-y-3">
            <h2 className="text-sm font-semibold text-fg">{t("raffles.winners")}</h2>
            {data.current_winners.length === 0 ? (
              <p className="text-sm text-fg-muted">{t("raffles.noWinners")}</p>
            ) : (
              data.current_winners.map((entry) => (
                <WinnerCard key={entry.id} accountId={accountId} raffle={data} entry={entry} />
              ))
            )}
          </section>

          {data.discarded.length > 0 ? (
            <section className="space-y-1.5 text-sm">
              <h2 className="font-semibold text-fg">{t("raffles.discarded")}</h2>
              <ul className="space-y-1 text-fg-muted">
                {data.discarded.map((entry) => (
                  <li key={entry.id}>
                    {entry.position}. @{entry.username ?? "—"}: {entry.discard_reason}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          <section className="space-y-3 rounded-md border border-glass bg-surface p-4">
            <h2 className="text-sm font-semibold text-fg">{t("raffles.proof")}</h2>
            <p className="text-sm text-fg-muted">
              {t("raffles.proofText", {
                count: data.entries,
                date: data.drawn_at ? when(data.drawn_at) : "",
              })}
            </p>
            <p className="break-all font-mono text-xs text-fg-muted">{data.seed}</p>
            <div className="flex flex-wrap gap-2">
              {(["csv", "xlsx"] as const).map((format) => (
                <a
                  key={format}
                  href={raffleExportUrl(accountId, raffleId, format)}
                  download
                  className={buttonVariants({ size: "sm", variant: "secondary" })}
                >
                  <Download className="h-4 w-4" aria-hidden />
                  {t(format === "csv" ? "polls.exportCsv" : "polls.exportXlsx")}
                </a>
              ))}
            </div>
          </section>
        </>
      )}
    </>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className="break-words text-fg">{value}</dd>
    </div>
  );
}
