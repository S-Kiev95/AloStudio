"use client";

import { ArrowLeft, MessagesSquare, RefreshCw, Sparkles, Trash2, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { selectClassName } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  COMPLAINT_STATUSES,
  type Complaint,
  type ComplaintIdentity,
  type ComplaintStatus,
  complaintProblemKey,
  NOTES_MAX,
  useAssessComplaint,
  useComplaint,
  useDeleteComplaint,
  useReviewComplaint,
} from "@/lib/api/complaints";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { translateOr } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

import { ComplaintStatusBadge, IdentityBadge, VerdictBadge, ViaIcon } from "./complaint-badges";

type Verified = "unset" | "yes" | "no";

function toVerified(value: boolean | null): Verified {
  return value === null ? "unset" : value ? "yes" : "no";
}

/** One complaint: who they said they are, what happened, the AI's view and
 *  a person's review. */
export function ComplaintDetail({ accountId, complaintId }: { accountId: string; complaintId: number }) {
  const t = useT();
  const intlTag = useIntlTag();
  const confirm = useConfirm();
  const router = useRouter();
  const isAdmin = useIsAccountAdmin(accountId);
  const { data: complaint, isLoading, isError } = useComplaint(accountId, complaintId);
  const remove = useDeleteComplaint(accountId);
  const [error, setError] = useState<string | null>(null);

  if (isLoading) return <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>;
  if (isError || !complaint) {
    return (
      <ErrorState
        bare
        className="items-center p-8 text-center"
        message={t("complaints.detail.loadFailed")}
      />
    );
  }

  const when = (iso: string) => new Date(iso).toLocaleString(intlTag, { dateStyle: "medium", timeStyle: "short" });

  async function handleDelete() {
    if (!complaint) return;
    if (!(await confirm(t("complaints.detail.deleteConfirm", { code: complaint.code })))) return;
    try {
      await remove.mutateAsync(complaint.id);
      router.push(`/accounts/${accountId}/complaints`);
    } catch (err) {
      setError((err as { message?: string })?.message ?? t("actions.deleteFailed"));
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link
        href={`/accounts/${accountId}/complaints`}
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("complaints.detail.back")}
      </Link>
      <PageHeader
        title={`${complaint.code} · ${complaint.subject}`}
        signTitle={t("complaints.pageTitle")}
        actions={
          isAdmin ? (
            <Button size="sm" variant="ghost" onClick={() => void handleDelete()} disabled={remove.isPending}>
              <Trash2 className="h-4 w-4" aria-hidden />
              {t("actions.delete")}
            </Button>
          ) : undefined
        }
      />
      <div className="flex flex-wrap items-center gap-1.5">
        <ComplaintStatusBadge status={complaint.status} />
        <IdentityBadge complaint={complaint} />
        {complaint.assessment ? <VerdictBadge verdict={complaint.assessment} /> : null}
      </div>
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}

      <WhoCard accountId={accountId} complaint={complaint} />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ViaIcon via={complaint.via} className="text-fg-muted" />
            {t("complaints.detail.complaint")}
          </CardTitle>
          <p className="mt-1 text-xs text-fg-muted">
            {complaint.inbox_name
              ? t("complaints.detail.takenBy", {
                  via: t(`complaints.vias.${complaint.via}`),
                  inbox: complaint.inbox_name,
                  date: when(complaint.created_at),
                })
              : t("complaints.detail.takenByNoInbox", {
                  via: t(`complaints.vias.${complaint.via}`),
                  date: when(complaint.created_at),
                })}
          </p>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <Field label={t("complaints.detail.subject")}>{complaint.subject}</Field>
          <Field label={t("complaints.detail.what")}>
            <span className="whitespace-pre-wrap">{complaint.detail}</span>
          </Field>
          <Field label={t("complaints.detail.request")}>
            {complaint.request ? (
              <span className="whitespace-pre-wrap">{complaint.request}</span>
            ) : (
              <span className="text-fg-muted">{t("complaints.detail.noRequest")}</span>
            )}
          </Field>
          {complaint.conversation_display_id ? (
            <Link
              href={`/accounts/${accountId}/conversations/${complaint.conversation_display_id}`}
              className="inline-flex items-center gap-1.5 text-sm font-medium text-fg underline-offset-2 hover:underline"
            >
              <MessagesSquare className="h-4 w-4" aria-hidden />
              {t("complaints.detail.openConversation")}
            </Link>
          ) : null}
        </CardContent>
      </Card>

      <AssessmentCard accountId={accountId} complaint={complaint} />
      <ReviewCard accountId={accountId} complaint={complaint} when={when} />
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs font-medium text-fg-muted">{label}</p>
      <p className="mt-0.5 text-fg">{children}</p>
    </div>
  );
}

const CHECK_STYLES: Record<ComplaintIdentity, string> = {
  match: "text-success",
  mismatch: "text-danger",
  unknown: "text-fg-muted",
};

function WhoCard({ accountId, complaint }: { accountId: string; complaint: Complaint }) {
  const t = useT();
  const review = useReviewComplaint(accountId, complaint.id);
  const detail = complaint.identity_detail ?? {};
  const label = complaint.id_label.charAt(0).toUpperCase() + complaint.id_label.slice(1);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <UserRound className="h-4 w-4 text-fg-muted" aria-hidden />
          {t("complaints.detail.who")}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("complaints.detail.name")}>{complaint.claimed_name}</Field>
          <Field label={t("complaints.detail.datum", { label })}>{complaint.claimed_id}</Field>
        </div>

        {detail.unproved ? (
          <p className="rounded-lg bg-warning/10 px-3 py-2 text-xs text-fg">{t("complaints.detail.unprovedHint")}</p>
        ) : (
          <ul className="space-y-1 text-xs">
            {detail.name ? (
              <li>
                <span className="font-medium text-fg">{t("complaints.detail.nameCheck")}:</span>{" "}
                <span className={CHECK_STYLES[detail.name]}>{t(`complaints.detail.checks.${detail.name}`)}</span>
              </li>
            ) : null}
            {detail.id ? (
              <li>
                <span className="font-medium text-fg">{t("complaints.detail.datumCheck", { label })}:</span>{" "}
                <span className={CHECK_STYLES[detail.id]}>{t(`complaints.detail.checks.${detail.id}`)}</span>
              </li>
            ) : (
              <li className="text-fg-muted">{t("complaints.detail.noDatumField")}</li>
            )}
          </ul>
        )}

        <div className="flex items-center gap-3 rounded-lg border border-glass px-3 py-2">
          {complaint.contact ? (
            <>
              <Avatar name={complaint.contact.name ?? "?"} size="sm" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-fg">
                  {complaint.contact.name || t("conversations.contact.fallbackName", { id: complaint.contact.id })}
                </span>
                <span className="block truncate text-xs text-fg-muted">
                  {[complaint.contact.email, complaint.contact.phone_number].filter(Boolean).join(" · ") ||
                    t("complaints.detail.contact")}
                </span>
              </span>
              <Link
                href={`/accounts/${accountId}/contacts/${complaint.contact.id}`}
                className="shrink-0 text-sm font-medium text-fg underline-offset-2 hover:underline"
              >
                {t("complaints.detail.openContact")}
              </Link>
            </>
          ) : (
            <span className="text-sm text-fg-muted">{t("complaints.detail.noContact")}</span>
          )}
        </div>

        <div className="space-y-1.5">
          <p className="text-xs font-medium text-fg-muted">{t("complaints.detail.verified")}</p>
          <SegmentedControl<Verified>
            ariaLabel={t("complaints.detail.verified")}
            size="sm"
            value={toVerified(complaint.identity_verified)}
            onValueChange={(next) =>
              review.mutate({ identity_verified: next === "unset" ? null : next === "yes" })
            }
            options={[
              { value: "unset", label: t("complaints.detail.verifiedUnset") },
              { value: "yes", label: t("complaints.detail.verifiedYes") },
              { value: "no", label: t("complaints.detail.verifiedNo") },
            ]}
          />
          {review.error ? (
            <p role="alert" className="text-xs text-danger">
              {translateOr(t, complaintProblemKey(review.error), t("complaints.problems.failed"))}
            </p>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function AssessmentCard({ accountId, complaint }: { accountId: string; complaint: Complaint }) {
  const t = useT();
  const assess = useAssessComplaint(accountId, complaint.id);
  const state = complaint.assessment_status;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Sparkles className="h-4 w-4 text-fg-muted" aria-hidden />
          {t("complaints.detail.assessment")}
        </CardTitle>
        <p className="mt-1 text-xs text-fg-muted">{t("complaints.detail.assessmentHint")}</p>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {state === "done" && complaint.assessment ? (
          <div className="space-y-2">
            <VerdictBadge verdict={complaint.assessment} />
            {complaint.assessment_reason ? (
              <p className="whitespace-pre-wrap text-fg">{complaint.assessment_reason}</p>
            ) : null}
          </div>
        ) : state === "pending" ? (
          <p role="status" className="text-fg-muted">
            {t("complaints.detail.pending")}
          </p>
        ) : state === "failed" ? (
          <p className="text-danger">{t("complaints.detail.failed")}</p>
        ) : (
          <p className="text-fg-muted">{t("complaints.detail.unavailable")}</p>
        )}
        {state !== "pending" ? (
          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" variant="secondary" onClick={() => assess.mutate()} loading={assess.isPending}>
              <RefreshCw className="h-4 w-4" aria-hidden />
              {t("complaints.detail.assessAgain")}
            </Button>
            {assess.error ? (
              <span role="alert" className="text-sm text-danger">
                {translateOr(t, complaintProblemKey(assess.error), t("complaints.problems.failed"))}
              </span>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

function ReviewCard({
  accountId,
  complaint,
  when,
}: {
  accountId: string;
  complaint: Complaint;
  when: (iso: string) => string;
}) {
  const t = useT();
  const review = useReviewComplaint(accountId, complaint.id);
  const [status, setStatus] = useState<ComplaintStatus>(complaint.status);
  const [notes, setNotes] = useState(complaint.notes ?? "");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setStatus(complaint.status);
    setNotes(complaint.notes ?? "");
  }, [complaint.status, complaint.notes]);

  async function submit() {
    setSaved(false);
    try {
      await review.mutateAsync({ status, notes });
      setSaved(true);
    } catch {
      // shown below from review.error
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("complaints.detail.review")}</CardTitle>
        {complaint.reviewed_by && complaint.reviewed_at ? (
          <p className="mt-1 text-xs text-fg-muted">
            {t("complaints.detail.reviewedBy", { name: complaint.reviewed_by, date: when(complaint.reviewed_at) })}
          </p>
        ) : null}
      </CardHeader>
      <CardContent className="space-y-3">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-fg-muted">{t("complaints.detail.status")}</span>
          <select
            value={status}
            onChange={(e) => {
              setSaved(false);
              setStatus(e.target.value as ComplaintStatus);
            }}
            className={cn(selectClassName(), "w-full sm:w-72")}
          >
            {COMPLAINT_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`complaints.statuses.${s}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-fg-muted">{t("complaints.detail.notes")}</span>
          <Textarea
            rows={4}
            value={notes}
            maxLength={NOTES_MAX}
            placeholder={t("complaints.detail.notesPlaceholder")}
            onChange={(e) => {
              setSaved(false);
              setNotes(e.target.value);
            }}
          />
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" onClick={() => void submit()} loading={review.isPending}>
            {t("complaints.detail.save")}
          </Button>
          {saved ? (
            <span role="status" className="text-sm text-success">
              {t("complaints.detail.saved")}
            </span>
          ) : null}
          {review.error ? (
            <span role="alert" className="text-sm text-danger">
              {translateOr(t, complaintProblemKey(review.error), t("complaints.problems.failed"))}
            </span>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
