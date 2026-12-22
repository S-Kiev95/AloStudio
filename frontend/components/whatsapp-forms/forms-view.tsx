"use client";

import { ArrowLeft, ClipboardList, Download, ExternalLink, Eye, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { FormCrosstab, useCrosstabPick } from "@/components/survey-stats/form-crosstab";
import { SurveyStatsView, useSurveyFilters } from "@/components/survey-stats/survey-stats-view";
import { Button, buttonVariants } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { Select } from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FormBuilder } from "@/components/whatsapp-forms/form-builder";
import { useInboxes } from "@/lib/api/inboxes";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { formStatsExportUrl, useFormStats } from "@/lib/api/survey-stats";
import {
  type WhatsappForm,
  answerText,
  questionsText,
  usePreviewWhatsappForm,
  useDeleteWhatsappForm,
  useWhatsappFormReport,
  useWhatsappForms,
  whatsappFormExportUrl,
} from "@/lib/api/whatsapp-forms";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";

/** The account's WhatsApp forms: write one, and see what each contact sent.
 *  Forms are sent from a WhatsApp chat or a template's button. */
export function FormsView({ accountId }: { accountId: string }) {
  const t = useT();
  // Submissions name every contact who answered: administrators only, like
  // campaigns and polls. Agents see the forms they can send.
  const isAdmin = useIsAccountAdmin(accountId);
  const { data, isLoading, isError } = useWhatsappForms(accountId);
  const [openId, setOpenId] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);

  if (openId != null) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <FormReportView accountId={accountId} formId={openId} onBack={() => setOpenId(null)} />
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
        title={t("whatsappForms.pageTitle")}
        actions={
          writing ? null : (
            <Button type="button" size="sm" onClick={() => setWriting(true)}>
              <Plus className="h-4 w-4" aria-hidden />
              {t("whatsappForms.new")}
            </Button>
          )
        }
      />
      <p className="text-sm text-fg-muted">
        {t("whatsappForms.intro")} {t("whatsappForms.howToSend")}
      </p>
      <p className="text-xs text-fg-muted">{t("whatsappForms.metaNote")}</p>

      {writing ? (
        <div className="rounded-md border border-glass bg-surface p-4">
          <FormBuilder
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
            message={t("whatsappForms.loadFailed")}
          />
        ) : (data ?? []).length === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("whatsappForms.empty")}</p>
        ) : (
          <ul className="divide-y divide-glass">
            {(data ?? []).map((form) => (
              <li key={form.id}>
                <button
                  type="button"
                  disabled={!isAdmin}
                  onClick={() => setOpenId(form.id)}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left enabled:hover:bg-hover-glass"
                >
                  <ClipboardList className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium text-fg">
                      {form.title}
                    </span>
                    <span className="block truncate text-xs text-fg-muted">
                      {questionsText(form, t)}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-fg-muted">{responsesText(form, t)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function responsesText(form: Pick<WhatsappForm, "responses">, t: ReturnType<typeof useT>): string {
  return form.responses === 1
    ? t("whatsappForms.responsesOne")
    : t("whatsappForms.responses", { count: form.responses });
}

function FormReportView({
  accountId,
  formId,
  onBack,
}: {
  accountId: string;
  formId: number;
  onBack: () => void;
}) {
  const t = useT();
  const locale = useLocale();
  const confirm = useConfirm();
  const isAdmin = useIsAccountAdmin(accountId);
  const { data, isLoading, isError } = useWhatsappFormReport(accountId, formId);
  const remove = useDeleteWhatsappForm(accountId);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"stats" | "submissions">("stats");
  const filters = useSurveyFilters();
  const stats = useFormStats(accountId, formId, filters.query);
  // Kept here so the questions picked stay when switching tabs.
  const pick = useCrosstabPick(data?.questions ?? []);

  async function onDelete() {
    if (!data) return;
    if (!(await confirm(t("whatsappForms.deleteConfirm", { title: data.title })))) return;
    setError(null);
    try {
      await remove.mutateAsync(formId);
      onBack();
    } catch (err) {
      setError((err as Error).message || t("whatsappForms.deleteError"));
    }
  }

  return (
    <>
      <Button type="button" size="sm" variant="ghost" onClick={onBack}>
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("whatsappForms.back")}
      </Button>
      {isLoading ? (
        <p className="text-sm text-fg-muted">{t("common.loading")}</p>
      ) : isError || !data ? (
        <ErrorState
          bare
          className="items-start"
          message={t("whatsappForms.loadFailed")}
        />
      ) : (
        <>
          <PageHeader
            title={data.title}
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
                  {t("whatsappForms.delete")}
                </Button>
              ) : null
            }
          />
          {error ? (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          ) : null}

          <FormPreview accountId={accountId} formId={formId} />

          <Tabs value={tab} onValueChange={(next) => setTab(next as "stats" | "submissions")}>
            <TabsList aria-label={data.title}>
              <TabsTrigger value="stats">{t("surveyStats.tabStats")}</TabsTrigger>
              <TabsTrigger value="submissions">{t("whatsappForms.submissions")}</TabsTrigger>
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
              agentPrompt={t("surveyStats.agentPromptForm", { title: data.title, id: formId })}
              exportUrl={(format) => formStatsExportUrl(accountId, formId, filters.query, format)}
            >
              <FormCrosstab accountId={accountId} formId={formId} pick={pick} query={filters.query} />
            </SurveyStatsView>
          ) : (
            <section className="overflow-hidden rounded-md border border-glass bg-surface">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-glass px-4 py-3">
                <h2 className="text-sm font-semibold text-fg">
                  {t("whatsappForms.submissions")}
                  <span className="ml-2 text-xs font-normal text-fg-muted">{responsesText(data, t)}</span>
                </h2>
                <div className="flex flex-wrap gap-2">
                  <a
                    href={whatsappFormExportUrl(accountId, formId, "csv")}
                    download
                    className={buttonVariants({ size: "sm", variant: "secondary" })}
                  >
                    <Download className="h-4 w-4" aria-hidden />
                    {t("whatsappForms.exportCsv")}
                  </a>
                  <a
                    href={whatsappFormExportUrl(accountId, formId, "xlsx")}
                    download
                    className={buttonVariants({ size: "sm", variant: "secondary" })}
                  >
                    <Download className="h-4 w-4" aria-hidden />
                    {t("whatsappForms.exportXlsx")}
                  </a>
                </div>
              </div>
              {data.submissions.length === 0 ? (
                <p className="p-6 text-center text-sm text-fg-muted">
                  {t("whatsappForms.noSubmissions")}
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-fg-muted">
                      <tr>
                        <th className="whitespace-nowrap px-4 py-2 font-medium">
                          {t("whatsappForms.contact")}
                        </th>
                        <th className="whitespace-nowrap px-4 py-2 font-medium">
                          {t("whatsappForms.date")}
                        </th>
                        {data.questions.map((q) => (
                          <th
                            key={q.key}
                            title={q.label}
                            className="max-w-48 truncate px-4 py-2 font-medium"
                          >
                            {q.label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-glass">
                      {data.submissions.map((s) => (
                        <tr key={s.id}>
                          <td className="whitespace-nowrap px-4 py-2 text-fg">
                            {s.contact_name || s.phone_number || "—"}
                          </td>
                          <td className="whitespace-nowrap px-4 py-2 text-fg-muted">
                            {new Date(s.submitted_at).toLocaleString(INTL_TAGS[locale])}
                          </td>
                          {data.questions.map((q) => (
                            <td key={q.key} className="px-4 py-2 text-fg">
                              {answerText(s.answers[q.key]) || "—"}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}

/** Meta's web preview: how WhatsApp shows the form, without sending it to
 *  anyone. It goes through one of the account's WhatsApp inboxes. The
 *  inbox list doesn't say which ones are on the Cloud API, so all of them
 *  are offered, like the chat's form button; the backend refuses the rest. */
function FormPreview({ accountId, formId }: { accountId: string; formId: number }) {
  const t = useT();
  const inboxesQ = useInboxes(accountId);
  const preview = usePreviewWhatsappForm(accountId);
  const whatsapp = (inboxesQ.data ?? []).filter(
    (inbox) => inbox.channel_type === "Channel::Whatsapp",
  );
  const [inboxId, setInboxId] = useState<number | null>(null);
  const chosen = inboxId ?? whatsapp[0]?.id ?? null;
  const [error, setError] = useState<string | null>(null);

  async function open() {
    if (chosen == null) return;
    setError(null);
    try {
      await preview.mutateAsync({ formId, inboxId: chosen });
    } catch (err) {
      setError((err as Error).message || t("whatsappForms.previewError"));
    }
  }

  if (inboxesQ.isLoading) return null;
  return (
    <section className="space-y-2 rounded-md border border-glass bg-surface p-4">
      <h2 className="text-sm font-semibold text-fg">{t("whatsappForms.preview")}</h2>
      {whatsapp.length === 0 ? (
        <p className="text-xs text-fg-muted">{t("whatsappForms.previewNoInbox")}</p>
      ) : (
        <>
          <p className="text-xs text-fg-muted">{t("whatsappForms.previewHint")}</p>
          <div className="flex flex-wrap items-center gap-2">
            {whatsapp.length > 1 ? (
              <Select
                size="sm"
                aria-label={t("whatsappForms.previewInbox")}
                value={chosen ?? ""}
                onChange={(e) => {
                  setInboxId(Number(e.target.value));
                  preview.reset();
                }}
              >
                {whatsapp.map((inbox) => (
                  <option key={inbox.id} value={inbox.id}>
                    {inbox.name}
                  </option>
                ))}
              </Select>
            ) : null}
            <Button
              type="button"
              size="sm"
              variant="secondary"
              loading={preview.isPending}
              onClick={() => void open()}
            >
              <Eye className="h-4 w-4" aria-hidden />
              {t("whatsappForms.previewMake")}
            </Button>
            {preview.data ? (
              <a
                href={preview.data.preview_url}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonVariants({ size: "sm", variant: "ghost" })}
              >
                <ExternalLink className="h-4 w-4" aria-hidden />
                {t("whatsappForms.previewOpen")}
              </a>
            ) : null}
          </div>
        </>
      )}
      {error ? (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
