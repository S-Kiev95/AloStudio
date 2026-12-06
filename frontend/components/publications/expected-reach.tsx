"use client";

/** How a new post usually does on the channel (F18): the middle half of
 *  what its recent posts of the same kind got, from the backend's history
 *  (`GET /channels/{id}/expected`). Instagram only for now. */

import {
  type ExpectedFigure,
  type ExpectedKind,
  useChannelExpected,
} from "@/lib/api/publications";
import { useIntlTag, useT } from "@/lib/i18n/provider";

/** The kind Instagram will publish, from the editor's choices. */
export function expectedKind(
  postType: string,
  media: { type: string }[],
): ExpectedKind | null {
  if (postType === "story") return null;
  if (postType === "reels") return "reel";
  if (media.length > 1) return "carousel";
  // A single video goes out as a reel shared to the feed.
  if (media[0]?.type === "video") return "reel";
  return "image";
}

export function ExpectedReach({
  accountId,
  channelId,
  kind,
}: {
  accountId: string;
  channelId: number;
  kind: ExpectedKind;
}) {
  const t = useT();
  const intlTag = useIntlTag();
  const { data } = useChannelExpected(accountId, channelId, kind);
  if (!data) return null;

  if (!data.ready) {
    return (
      <p className="text-xs text-fg-muted">
        {t("publications.editor.expected.notReady", {
          posts: data.posts,
          needed: data.needed ?? 8,
        })}
      </p>
    );
  }

  const n = (v: number) => v.toLocaleString(intlTag);
  const line = (key: "reach" | "views" | "interactions", f: ExpectedFigure) =>
    t(`publications.editor.expected.${key}`, {
      mid: n(f.mid),
      low: n(f.low),
      high: n(f.high),
    });
  const figures = data.figures ?? {};
  const lines = (["reach", "views", "interactions"] as const)
    .filter((k) => figures[k])
    .map((k) => line(k, figures[k] as ExpectedFigure));

  return (
    <div className="space-y-0.5 rounded-md border border-glass bg-field px-2.5 py-2 text-xs">
      <p className="font-medium text-fg">
        {t(`publications.editor.expected.title.${kind}`)}
      </p>
      {lines.map((text) => (
        <p key={text} className="text-fg-muted">
          {text}
        </p>
      ))}
      <p className="text-fg-muted opacity-80">
        {data.same_kind
          ? t("publications.editor.expected.basisSame", { posts: data.posts })
          : t("publications.editor.expected.basisAll", { posts: data.posts })}
      </p>
    </div>
  );
}
