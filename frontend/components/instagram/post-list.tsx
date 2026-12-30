"use client";

import { ChevronRight, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { type InstagramPost, useInstagramPosts } from "@/lib/api/instagram-posts";
import { relativeTime } from "@/lib/time";

import { PostThumb } from "./post-media";
import { StateBadge } from "./state-badge";
import { INTL_TAGS } from "@/lib/i18n/config";
import { useLocale, useT } from "@/lib/i18n/provider";

/** What the API sends at a time (`list_posts`). */
const PAGE_SIZE = 25;

const STATE_TABS = [
  { value: undefined, label: "instagram.list.all" },
  { value: "pending", label: "instagram.list.pending" },
  { value: "published", label: "instagram.list.published" },
  { value: "failed", label: "instagram.list.failed" },
] as const;

export function PostList({ accountId }: { accountId: string }) {
  const t = useT();
  const [state, setState] = useState<string | undefined>(undefined);
  const [page, setPage] = useState(1);
  const { data, isLoading, isError } = useInstagramPosts(accountId, { state, page });
  const full = (data?.length ?? 0) >= PAGE_SIZE;

  return (
    <div className="space-y-3">
      <SegmentedControl
        ariaLabel={t("instagram.list.filter")}
        size="sm"
        value={state}
        onValueChange={(next) => {
          setState(next);
          setPage(1);
        }}
        options={STATE_TABS.map((o) => ({ ...o, label: t(o.label) }))}
      />

      <div className="overflow-hidden rounded-md border border-glass bg-surface">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("publications.calendar.loadFailed")}
          />
        ) : (data?.length ?? 0) === 0 ? (
          <p className="p-8 text-center text-sm text-fg-muted">
            {t("instagram.list.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-glass">
            {data?.map((p) => (
              <PostRow key={p.id} accountId={accountId} post={p} />
            ))}
          </ul>
        )}

        {page > 1 || full ? (
          <div className="flex items-center justify-between border-t border-glass px-4 py-2.5 text-xs text-fg-muted">
            <span className="font-numeric tabular-nums">{t("actions.page", { n: page })}</span>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                {t("actions.previous")}
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={!full}
                onClick={() => setPage((p) => p + 1)}
              >
                {t("actions.next")}
              </Button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function PostRow({ accountId, post }: { accountId: string; post: InstagramPost }) {
  const t = useT();
  const locale = useLocale();
  const when =
    post.state === "published" && post.published_at
      ? t("instagram.list.publishedAt", {
          when: new Date(post.published_at).toLocaleString(INTL_TAGS[locale]),
        })
      : post.scheduled_for
        ? t("instagram.list.scheduledAt", {
            when: new Date(post.scheduled_for).toLocaleString(INTL_TAGS[locale]),
          })
        : t("instagram.list.createdAt", { when: relativeTime(post.created_at, locale) });

  return (
    <li className="flex items-center gap-1 pr-2 transition-colors hover:bg-hover-glass">
      <Link
        href={`/accounts/${accountId}/instagram/posts/${post.id}`}
        className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-neon"
      >
        <PostThumb post={post} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm text-fg">
            {post.caption?.trim() || (
              <span className="text-fg-muted">{t("instagram.list.noCaption")}</span>
            )}
          </p>
          <p className="mt-0.5 flex items-center gap-1.5 text-xs text-fg-muted">
            <span className="font-medium uppercase tracking-wide">
              {post.media_type}
            </span>
            <span aria-hidden>·</span>
            <span className="truncate font-numeric tabular-nums">{when}</span>
          </p>
          {post.state === "failed" && post.error_message ? (
            <p className="truncate text-xs text-danger">{post.error_message}</p>
          ) : null}
        </div>
        <StateBadge state={post.state} />
      </Link>
      {post.ig_permalink ? (
        <a
          href={post.ig_permalink}
          target="_blank"
          rel="noreferrer"
          aria-label={t("instagram.post.viewOnInstagram")}
          className="rounded-md p-1.5 text-fg-muted hover:bg-hover-glass hover:text-fg"
        >
          <ExternalLink className="h-4 w-4" aria-hidden />
        </a>
      ) : null}
      <ChevronRight className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
    </li>
  );
}
