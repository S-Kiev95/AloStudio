"use client";

import { ArrowLeft, Download, ListChecks, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PollForm } from "@/components/polls/poll-form";
import { PageHeader } from "@/components/shell/page-header";
import { SurveyStatsView, useSurveyFilters } from "@/components/survey-stats/survey-stats-view";
import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useIsAccountAdmin } from "@/lib/api/profile";
import {
  type Poll,
  pollExportUrl,
  useDeletePoll,
  usePollReport,
  usePolls,
} from "@/lib/api/polls";
import { pollStatsExportUrl, usePollStats } from "@/lib/api/survey-stats";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";

/** The account's polls: write one, and see each one's statistics and who
 *  answered what. Polls are sent from a WhatsApp chat or a campaign. */
export function PollsView({ accountId }: { accountId: string }) {
  const t = useT();
  // Results name every contact who answered: administrators only, like
  // campaigns. Agents see the polls they can send.
  const isAdmin = useIsAccountAdmin(accountId);
  const { data, isLoading, isError } = usePolls(accountId);
  const [openId, setOpenId] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);

  if (openId != null) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <PollReportView accountId={accountId} pollId={openId} onBack={() => setOpenId(null)} />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {/* Reached from Campañas, which is where it goes back to. */}
      <Link
        href={`/accounts/${accountId}/campaigns`}
        className={buttonVariants({ size: "sm", variant: "ghost" })}
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("nav.campaigns")}
      </Link>
      <PageHeader
        title={t("polls.pageTitle")}
        actions={
          writing ? null : (
            <Button type="button" size="sm" onClick={() => setWriting(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              {t("polls.new")}
            </Button>
          )
        }
      />
      <p className="text-sm text-fg-muted">
        {t("polls.intro")} {t("polls.howToSend")}
      </p>

      {writing ? (
        <div className="rounded-md border border-glass bg-surface p-4">
          <PollForm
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
            message={t("polls.loadFailed")}
          />
        ) : (data ?? []).length === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("polls.empty")}</p>
        ) : (
          <ul className="divide-y divide-glass">
            {(data ?? []).map((poll) => (
              <li key={poll.id}>
                <button
                  type="button"
                  disabled={!isAdmin}
                  onClick={() => setOpenId(poll.id)}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left enabled:hover:bg-hover-glass"
                >
                  <ListChecks className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium text-fg">
                      {poll.question}
                    </span>
                    <span className="block truncate text-xs text-fg-muted">
                      {poll.options.join(" · ")}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-fg-muted">{answersText(poll, t)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function answersText(poll: Pick<Poll, "answers">, t: ReturnType<typeof useT>): string {
  return poll.answers === 1 ? t("polls.answersOne") : t("polls.answers", { count: poll.answers });
}

function PollReportView({
  accountId,
  pollId,
  onBack,
}: {
  accountId: string;
  pollId: number;
  onBack: () => void;
}) {
  const t = useT();
  const locale = useLocale();
  const confirm = useConfirm();
  const isAdmin = useIsAccountAdmin(accountId);
  const { data, isLoading, isError } = usePollReport(accountId, pollId);
  const remove = useDeletePoll(accountId);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"stats" | "responses">("stats");
  const filters = useSurveyFilters();
  const stats = usePollStats(accountId, pollId, filters.query);

  async function onDelete() {
    if (!data) return;
    if (!(await confirm(t("polls.deleteConfirm", { question: data.question })))) return;
    setError(null);
    try {
      await remove.mutateAsync(pollId);
      onBack();
    } catch (err) {
      setError((err as Error).message || t("polls.deleteError"));
    }
  }

  return (
    <>
      <Button type="button" size="sm" variant="ghost" onClick={onBack}>
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("polls.back")}
      </Button>
      {isLoading ? (
        <p className="text-sm text-fg-muted">{t("common.loading")}</p>
      ) : isError || !data ? (
        <ErrorState
          bare
          className="items-start"
          message={t("polls.loadFailed")}
        />
      ) : (
        <>
          <PageHeader
            title={data.question}
            actions={
              isAdmin ? (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  loading={remove.isPending}
                  onClick={() => void onDelete()}
                >
                  <Trash2 className="h-4 w-4" aria-hidden />
                  {t("polls.delete")}
                </Button>
              ) : null
            }
          />
          {error ? (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          ) : null}

          <Tabs value={tab} onValueChange={(next) => setTab(next as "stats" | "responses")}>
            <TabsList aria-label={data.question}>
              <TabsTrigger value="stats">{t("surveyStats.tabStats")}</TabsTrigger>
              <TabsTrigger value="responses">{t("polls.responses")}</TabsTrigger>
            </TabsList>
          </Tabs>

          {tab === "stats" ? (
            <SurveyStatsView
              accountId={accountId}
              stats={stats.data}
              isLoading={stats.isLoading}
              isError={stats.isError}
              isRefreshing={stats.isPlaceholderData}
              filters={filters}
              agentPrompt={t("surveyStats.agentPromptPoll", { question: data.question, id: pollId })}
              exportUrl={(format) => pollStatsExportUrl(accountId, pollId, filters.query, format)}
            />
          ) : (
            <section className="overflow-hidden rounded-md border border-glass bg-surface">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-glass px-4 py-3">
                <h2 className="text-sm font-semibold text-fg">
                  {t("polls.responses")}
                  <span className="ml-2 text-xs font-normal text-fg-muted">{answersText(data, t)}</span>
                </h2>
                <div className="flex flex-wrap gap-2">
                  <a
                    href={pollExportUrl(accountId, pollId, "csv")}
                    download
                    className={buttonVariants({ size: "sm", variant: "secondary" })}
                  >
                    <Download className="h-4 w-4" aria-hidden />
                    {t("polls.exportCsv")}
                  </a>
                  <a
                    href={pollExportUrl(accountId, pollId, "xlsx")}
                    download
                    className={buttonVariants({ size: "sm", variant: "secondary" })}
                  >
                    <Download className="h-4 w-4" aria-hidden />
                    {t("polls.exportXlsx")}
                  </a>
                </div>
              </div>
              {data.responses.length === 0 ? (
                <p className="p-6 text-center text-sm text-fg-muted">{t("polls.noResponses")}</p>
              ) : (
                <table className="w-full text-sm">
                  <thead className="text-left text-xs text-fg-muted">
                    <tr>
                      <th className="px-4 py-2 font-medium">{t("polls.contact")}</th>
                      <th className="px-4 py-2 font-medium">{t("polls.answer")}</th>
                      <th className="px-4 py-2 font-medium">{t("polls.date")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-glass">
                    {data.responses.map((r) => (
                      <tr key={r.contact_id}>
                        <td className="px-4 py-2 text-fg">
                          {r.contact_name || r.phone_number || "—"}
                        </td>
                        <td className="px-4 py-2 text-fg">{r.option}</td>
                        <td className="px-4 py-2 text-fg-muted">
                          {new Date(r.answered_at).toLocaleString(INTL_TAGS[locale])}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}
