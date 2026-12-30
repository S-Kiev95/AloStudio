"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import { NetworkIcon, networkLabel } from "@/components/publications/network-icon";
import { Button } from "@/components/ui/button";
import type { AgentPendingAction } from "@/lib/api/agent";
import { cn } from "@/lib/utils";

import { formatPendingSchedule } from "./agent-time";
import { useLocale, useT } from "@/lib/i18n/provider";

// Only for what a service asks, which is rare: not in every page's bundle.
// Without its own ``loading``, the whole chat goes blank until it arrives.
const Markdown = dynamic(() => import("react-markdown"), { loading: () => null });

const MAX_COLLAPSED_LINES = 8;
const MAX_COLLAPSED_CHARS = 480;

export function PendingActionCard({
  action,
  canWrite,
  disabled = false,
  isConfirming,
  isRejecting,
  error,
  onConfirm,
  onReject,
}: {
  action: AgentPendingAction;
  canWrite: boolean;
  disabled?: boolean;
  isConfirming: boolean;
  isRejecting: boolean;
  error: string | null;
  /** ``choice``: the option of the service's question they picked. */
  onConfirm: (choice?: string) => void;
  onReject: () => void;
}) {
  const t = useT();
  const locale = useLocale();
  const [expanded, setExpanded] = useState(false);
  const [chosen, setChosen] = useState("");

  const publication = action.publication;
  const content = publication?.content ?? "";
  const hasContent = content.trim().length > 0;
  const isCollapsible =
    content.split("\n").length > MAX_COLLAPSED_LINES ||
    Array.from(content).length > MAX_COLLAPSED_CHARS;

  const isCancel = action.tool === "cancel_publication";
  const approval = action.approval;

  return (
    // The halo's box, no wider than the chat's margin: past it, the messages
    // scrolled sideways. The light itself is narrower and looks the same.
    <div
      data-testid="agent-pending-action-card"
      className="glass-card space-y-3 rounded-md p-4 [--bg-pad:16px]"
    >
      <h3 className="text-sm font-semibold text-fg">{action.title}</h3>

      {!publication && action.details?.length ? (
        <dl className="space-y-1.5 text-sm">
          {action.details.map((d, i) => (
            <div key={`${i}-${d.label}`} className="flex flex-wrap gap-x-2">
              <dt className="text-fg-muted">{d.label}</dt>
              <dd className="min-w-0 whitespace-pre-wrap break-words text-fg">{d.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {approval ? (
        <div className="space-y-2 break-words text-sm text-fg [&_pre]:whitespace-pre-wrap">
          {/* It quotes the mail: no pictures to load, no links to follow. */}
          <Markdown disallowedElements={["a", "img"]} unwrapDisallowed>
            {approval.message}
          </Markdown>
          <p className="font-medium">{approval.question}</p>
        </div>
      ) : null}

      {publication && publication.channels.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          {publication.channels.map((ch) => (
            <span
              key={ch.id}
              className="inline-flex items-center gap-1.5 rounded-sm border border-glass bg-field px-2 py-1 text-xs font-medium text-fg"
            >
              <NetworkIcon network={ch.network} />
              <span>{ch.name?.trim() || networkLabel(ch.network)}</span>
            </span>
          ))}
        </div>
      ) : null}

      {/* YouTube: what the person approves includes the title and who sees it. */}
      {publication?.channels.map((ch) =>
        ch.network === "youtube" && ch.settings ? (
          <dl key={ch.id} className="space-y-1.5 text-sm">
            <div className="flex flex-wrap gap-x-2">
              <dt className="text-fg-muted">{t("publications.youtube.title")}</dt>
              <dd className="min-w-0 break-words text-fg">{ch.settings.title}</dd>
            </div>
            <div className="flex flex-wrap gap-x-2">
              <dt className="text-fg-muted">{t("publications.youtube.whoCanSee")}</dt>
              <dd className="text-fg">
                {t(`publications.youtube.privacy.${ch.settings.privacy_status ?? "private"}`)}
              </dd>
            </div>
          </dl>
        ) : null,
      )}

      {hasContent ? (
        <div>
          <p
            className={cn(
              "whitespace-pre-wrap break-words text-sm text-fg",
              !expanded && isCollapsible && "line-clamp-[8]",
            )}
          >
            {content}
          </p>
          {isCollapsible ? (
            <button
              type="button"
              onClick={() => setExpanded((prev) => !prev)}
              className="mt-1 text-xs font-medium text-info hover:underline"
            >
              {expanded ? t("agent.pending.seeLess") : t("agent.pending.seeMore")}
            </button>
          ) : null}
        </div>
      ) : null}

      {publication && publication.media.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {publication.media.map((m, idx) => (
            <div
              key={m.id ?? `${m.url}-${idx}`}
              className="h-16 w-16 shrink-0 overflow-hidden rounded-md border border-glass bg-field"
            >
              {m.type === "video" ? (
                <video
                  src={m.url}
                  preload="metadata"
                  muted
                  className="h-full w-full object-cover"
                />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={m.url}
                  alt={t("publications.detail.mediaNumber", { n: idx + 1 })}
                  loading="lazy"
                  className="h-full w-full object-cover"
                />
              )}
            </div>
          ))}
        </div>
      ) : null}

      {publication ? (
        <p className="font-numeric text-xs font-medium tabular-nums text-fg-muted">
          {formatPendingSchedule(action, locale)}
        </p>
      ) : null}

      {error ? (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : null}

      {approval ? (
        // Its options and no others: one of them is always the «no».
        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          {approval.options.map((option, i) => (
            <Button
              key={option.value}
              type="button"
              size="sm"
              // Its labels can take two lines on a phone.
              className="h-auto min-h-9 py-1.5"
              variant={i === 0 ? "primary" : "secondary"}
              loading={isConfirming && chosen === option.value}
              disabled={isConfirming || disabled || !canWrite}
              onClick={() => {
                setChosen(option.value);
                onConfirm(option.value);
              }}
            >
              {option.label}
            </Button>
          ))}
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          {canWrite ? (
            <Button
              type="button"
              size="sm"
              variant={isCancel ? "destructive" : "primary"}
              loading={isConfirming}
              disabled={isRejecting || disabled}
              onClick={() => onConfirm()}
            >
              {action.confirm_label}
            </Button>
          ) : null}
          <Button
            type="button"
            size="sm"
            variant="secondary"
            loading={isRejecting}
            disabled={isConfirming || disabled}
            onClick={onReject}
          >
            {t("actions.cancel")}
          </Button>
        </div>
      )}

      <p className="text-xs text-fg-muted">
        {t("agent.pending.changeHint")}
      </p>
    </div>
  );
}
