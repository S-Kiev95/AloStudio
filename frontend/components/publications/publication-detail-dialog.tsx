"use client";

import {
  ExternalLink,
  Pencil,
  RefreshCw,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { formatDateTimeLocal } from "@/components/agenda/week-utils";
import { Button } from "@/components/ui/button";
import {
  canDeletePublication,
  canEditPublication,
  canRefreshMetrics,
  canRetryPublication,
  type MetricName,
  type ParsedPublicationError,
  parsePublicationError,
  type Publication,
  useDeletePublication,
  usePublication,
  useRefreshPublicationMetrics,
  useRetryPublication,
} from "@/lib/api/publications";

import { ChannelAvatar, channelDisplayName, networkLabel } from "./network-icon";
import { PublicationErrorAlert } from "./publication-error-alert";
import { TargetComments } from "./target-comments";
import {
  PublicationStateBadge,
  TargetStateBadge,
} from "./publication-state-badge";
import { useIntlTag, useT } from "@/lib/i18n/provider";
import { createTranslate, type MessageKey, type Translate } from "@/lib/i18n/translate";
import { animateDialogIn } from "@/lib/motion/neon-motion";
import { useConfirm } from "@/components/ui/confirm-dialog";

const METRIC_FIELDS: { key: MetricName; label: MessageKey }[] = [
  { key: "views", label: "publications.metrics.views" },
  { key: "reach", label: "publications.metrics.reach" },
  { key: "interactions", label: "publications.metrics.interactions" },
  { key: "likes", label: "publications.metrics.likes" },
  { key: "comments", label: "publications.metrics.comments" },
  { key: "shares", label: "publications.metrics.shares" },
  { key: "saves", label: "publications.metrics.saves" },
];

/** Shown only when the network reports them (Instagram, by kind of post). */
const EXTRA_METRIC_FIELDS: { key: MetricName; label: MessageKey }[] = [
  { key: "reposts", label: "publications.metrics.reposts" },
  { key: "profile_visits", label: "publications.metrics.profileVisits" },
  { key: "profile_activity", label: "publications.metrics.profileActivity" },
  { key: "follows", label: "publications.metrics.follows" },
  { key: "replies", label: "publications.metrics.replies" },
  { key: "navigation", label: "publications.metrics.navigation" },
  { key: "link_clicks", label: "publications.metrics.linkClicks" },
  { key: "avg_watch_time_ms", label: "publications.metrics.avgWatchTime" },
  { key: "watch_time_ms", label: "publications.metrics.watchTime" },
];

/** Milliseconds as "7,3 s", "4 min 10 s" or "2 h 5 min". */
export function formatDurationMs(ms: number, intlTag?: string): string {
  const seconds = ms / 1000;
  if (seconds < 60) {
    return `${seconds.toLocaleString(intlTag, { maximumFractionDigits: 1 })} s`;
  }
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) {
    return `${minutes} min ${Math.round(seconds % 60)} s`;
  }
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function formatFieldValue(key: MetricName, val: number | undefined, intlTag?: string): string {
  if (val != null && key.endsWith("_ms")) return formatDurationMs(val, intlTag);
  return formatMetricValue(val, intlTag);
}

export function formatUpdatedAgo(
  iso: string | null | undefined,
  t: Translate = createTranslate("es"),
): string {
  if (!iso) return "";
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms)) return "";
  const diffSec = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (diffSec < 60) return t("publications.detail.updatedJustNow");
  const min = Math.round(diffSec / 60);
  if (min < 60) return t("publications.detail.updatedAgo", { ago: t("time.minutesAgo", { n: min }) });
  const hr = Math.round(min / 60);
  if (hr < 24) return t("publications.detail.updatedAgo", { ago: t("time.hoursAgo", { n: hr }) });
  const days = Math.round(hr / 24);
  return t("publications.detail.updatedAgo", { ago: t("time.daysAgo", { n: days }) });
}

export function formatMetricValue(
  val: number | null | undefined,
  intlTag?: string,
): string {
  return val == null ? "—" : val.toLocaleString(intlTag);
}

export function PublicationDetailDialog({
  accountId,
  publication,
  open,
  onClose,
  isAdmin,
  onEdit,
}: {
  accountId: string;
  publication: Publication | null;
  open: boolean;
  onClose: () => void;
  isAdmin: boolean;
  onEdit?: (pub: Publication) => void;
}) {
  const confirm = useConfirm();
  const intlTag = useIntlTag();
  const t = useT();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState<ParsedPublicationError | null>(null);

  const detailQuery = usePublication(
    accountId,
    open && publication ? publication.id : null,
    publication ?? undefined,
  );
  const retryMutation = useRetryPublication(accountId);
  const refreshMutation = useRefreshPublicationMetrics(accountId);
  const deleteMutation = useDeletePublication(accountId);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (open) {
      if (!el.open) {
        if (typeof el.showModal === "function") {
          el.showModal();
        } else {
          el.setAttribute("open", "");
        }
      }
      return animateDialogIn(el);
    } else if (el.open) {
      if (typeof el.close === "function") {
        el.close();
      } else {
        el.removeAttribute("open");
      }
    }
  }, [open]);

  useEffect(() => {
    if (open) setError(null);
  }, [open, publication?.id]);

  const pub = detailQuery.data ?? publication;
  if (!open || !pub) return null;

  const dateIso = pub.published_at ?? pub.scheduled_for ?? pub.created_at;
  const dateLabel = dateIso ? formatDateTimeLocal(dateIso) : t("publications.detail.noDate");

  async function handleRetry() {
    if (!pub) return;
    setError(null);
    try {
      await retryMutation.mutateAsync(pub.id);
    } catch (err) {
      setError(
        parsePublicationError(err, t("publications.detail.retryFailed")),
      );
    }
  }

  async function handleRefreshMetrics() {
    if (!pub) return;
    setError(null);
    try {
      await refreshMutation.mutateAsync(pub.id);
    } catch (err) {
      setError(
        parsePublicationError(
          err,
          t("publications.detail.refreshFailed"),
        ),
      );
    }
  }

  async function handleDelete() {
    if (!pub) return;
    // What already went out: say where it is taken down, and where it stays.
    const out = pub.targets.filter((target) => target.state === "published");
    const names = (list: typeof out) =>
      [...new Set(list.map((target) => networkLabel(target.channel.network)))].join(", ");
    const down = out.filter((target) => target.supports_delete);
    const stays = out.filter((target) => !target.supports_delete);
    const message = [
      down.length ? t("publications.detail.deleteTakesDown", { networks: names(down) }) : "",
      stays.length ? t("publications.detail.deleteStaysUp", { networks: names(stays) }) : "",
      t("publications.detail.deleteConfirm"),
    ]
      .filter(Boolean)
      .join(" ");
    if (!(await confirm(message))) return;
    setError(null);
    try {
      await deleteMutation.mutateAsync(pub.id);
      onClose();
    } catch (err) {
      setError(
        parsePublicationError(err, t("publications.detail.deleteFailed")),
      );
    }
  }

  const showEdit = isAdmin && canEditPublication(pub.state) && Boolean(onEdit);
  const showRetry = isAdmin && canRetryPublication(pub.state);
  const showRefresh = isAdmin && canRefreshMetrics(pub.state);
  const showDelete = isAdmin && canDeletePublication(pub.state);

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="publication-detail-title"
      className="glass-dialog max-h-[92dvh] w-full max-w-2xl overflow-y-auto rounded-panel p-0 text-fg backdrop:bg-backdrop/75"
    >
      <div className="space-y-4 p-5">
        <div className="flex items-start justify-between gap-3 border-b border-glass pb-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2
                id="publication-detail-title"
                className="text-lg font-medium text-fg"
              >
                {t("publications.detail.title")}
              </h2>
              <PublicationStateBadge state={pub.state} />
            </div>
            <p className="font-numeric text-xs tabular-nums text-fg-muted">
              {dateLabel}
            </p>
          </div>

          <button
            type="button"
            aria-label={t("actions.closeDialog")}
            onClick={onClose}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md text-fg-muted hover:bg-hover-glass focus-visible:outline focus-visible:outline-2 focus-visible:outline-neon"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>

        <PublicationErrorAlert error={error} onDismiss={() => setError(null)} />

        {pub.content?.trim() ? (
          <div className="rounded-md border border-glass bg-field/60 p-3">
            <p className="whitespace-pre-wrap break-words text-sm text-fg">
              {pub.content}
            </p>
          </div>
        ) : null}

        {pub.media.length > 0 ? (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {pub.media.map((m, idx) => (
              <div
                key={`${m.url}-${idx}`}
                className="aspect-square overflow-hidden rounded-md border border-glass bg-field"
              >
                {m.type === "video" ? (
                  <video
                    controls
                    preload="metadata"
                    src={m.url}
                    className="h-full w-full object-cover"
                  >
                    <track kind="captions" />
                  </video>
                ) : (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={m.url}
                    alt={t("publications.detail.mediaNumber", { n: idx + 1 })}
                    className="h-full w-full object-cover"
                  />
                )}
              </div>
            ))}
          </div>
        ) : null}

        {/* Targets */}
        <div className="space-y-3">
          <h3 className="text-xs font-medium uppercase tracking-[0.08em] text-fg-muted">
            {t("publications.detail.targets", { count: pub.targets.length })}
          </h3>
          {pub.targets.map((target) => {
            const chName = channelDisplayName(target.channel);
            const hasMetrics =
              Object.keys(target.metrics ?? {}).length > 0 ||
              target.state === "published" ||
              Boolean(target.metrics_updated_at) ||
              Boolean(target.metrics_error);

            return (
              <div
                key={target.id}
                className="space-y-2.5 rounded-md border border-glass bg-surface-2 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <ChannelAvatar channel={target.channel} size="sm" />
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-fg">
                          {chName}
                        </span>
                        {target.settings?.post_type ? (
                          <span className="rounded-sm bg-field px-1.5 py-0.5 text-[10px] uppercase text-fg-muted">
                            {target.settings.post_type}
                          </span>
                        ) : null}
                      </div>
                      {target.channel.username &&
                      chName !== `@${target.channel.username}` ? (
                        <p className="text-xs text-fg-muted">
                          @{target.channel.username}
                        </p>
                      ) : null}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <TargetStateBadge state={target.state} />
                    {target.permalink ? (
                      <a
                        href={target.permalink}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs font-medium text-info hover:underline"
                      >
                        {t("publications.detail.viewOnNetwork")}
                        <ExternalLink className="h-3 w-3" aria-hidden />
                      </a>
                    ) : null}
                  </div>
                </div>

                {target.content_override ? (
                  <p className="whitespace-pre-wrap break-words rounded-sm border border-glass bg-field px-2.5 py-1.5 text-xs text-fg">
                    {target.content_override}
                  </p>
                ) : null}

                {target.error_message ? (
                  <div
                    role="alert"
                    className="rounded-sm border border-danger/30 bg-danger/5 px-2.5 py-2 text-xs text-danger"
                  >
                    {target.error_message}
                  </div>
                ) : null}

                {hasMetrics ? (
                  <div className="space-y-1.5 pt-1">
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {[
                        ...METRIC_FIELDS,
                        ...EXTRA_METRIC_FIELDS.filter(
                          (mf) => target.metrics?.[mf.key] != null,
                        ),
                      ].map((mf) => (
                        <div
                          key={mf.key}
                          className="rounded-sm border border-glass bg-field px-2.5 py-1.5"
                        >
                          <p className="text-[10px] uppercase tracking-wide text-fg-muted">
                            {t(mf.label)}
                          </p>
                          <p className="font-numeric text-sm font-semibold tabular-nums text-fg">
                            {formatFieldValue(mf.key, target.metrics?.[mf.key], intlTag)}
                          </p>
                        </div>
                      ))}
                    </div>

                    {target.metrics_error ? (
                      <p className="text-xs text-warning">
                        {target.metrics_error}
                      </p>
                    ) : target.metrics_updated_at ? (
                      <p className="text-xs text-fg-muted">
                        {formatUpdatedAgo(target.metrics_updated_at, t)}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                {target.warnings && target.warnings.length > 0 ? (
                  <ul className="space-y-1 rounded-sm border border-glass bg-field px-2.5 py-1.5 text-xs text-warning">
                    {target.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                ) : null}

                {target.supports_comments &&
                target.state === "published" &&
                target.external_id ? (
                  <TargetComments
                    accountId={accountId}
                    publicationId={pub.id}
                    targetId={target.id}
                    canReply={isAdmin}
                  />
                ) : null}
              </div>
            );
          })}
        </div>

        {/* Admin Actions */}
        {showEdit || showRetry || showRefresh || showDelete ? (
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-glass pt-3">
            {showEdit && onEdit ? (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => onEdit(pub)}
              >
                <Pencil className="h-4 w-4" aria-hidden />
                {t("actions.edit")}
              </Button>
            ) : null}

            {showRefresh ? (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                loading={refreshMutation.isPending}
                onClick={() => void handleRefreshMetrics()}
              >
                <RefreshCw className="h-4 w-4" aria-hidden />
                {t("publications.detail.refreshStats")}
              </Button>
            ) : null}

            {showRetry ? (
              <Button
                type="button"
                size="sm"
                loading={retryMutation.isPending}
                onClick={() => void handleRetry()}
              >
                <RotateCcw className="h-4 w-4" aria-hidden />
                {t("actions.retry")}
              </Button>
            ) : null}

            {showDelete ? (
              <Button
                type="button"
                size="sm"
                variant="destructive"
                loading={deleteMutation.isPending}
                onClick={() => void handleDelete()}
              >
                <Trash2 className="h-4 w-4" aria-hidden />
                {t("publications.media.delete")}
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>
    </dialog>
  );
}
