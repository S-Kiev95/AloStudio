"use client";

/** How a new post usually does on the channel (F18): the middle half of
 *  what its recent posts of the same kind got, from the backend's history
 *  (`GET /channels/{id}/expected`). Instagram only for now. */

import {
  type ExpectedFigure,
  type ExpectedHours,
  type ExpectedKind,
  type ExpectedSlot,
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

/** A day part's lift counts from this far off the channel's usual. */
const NOTABLE_LIFT = 20;

/** The hour (0–23) of a `datetime-local` value in the account's zone. */
export function hourIn(datetimeLocal: string, timeZone: string): number | null {
  const when = new Date(datetimeLocal);
  if (!datetimeLocal || Number.isNaN(when.getTime())) return null;
  const hour = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hour: "numeric",
    hourCycle: "h23",
  }).format(when);
  return Number(hour) % 24;
}

function HoursLines({
  hours,
  scheduledFor,
}: {
  hours: ExpectedHours;
  scheduledFor?: string;
}) {
  const t = useT();
  if (!hours.ready || !hours.slots || !hours.timezone) return null;
  const name = (s: ExpectedSlot) =>
    t("publications.editor.expected.slot", {
      name: t(`publications.editor.expected.slots.${s.key}`),
      from: s.from,
      to: s.to,
    });
  const best = hours.slots.find((s) => s.key === hours.best);
  const hour = scheduledFor ? hourIn(scheduledFor, hours.timezone) : null;
  const chosen =
    hour === null ? undefined : hours.slots.find((s) => s.from <= hour && hour < s.to);
  const weak = chosen && chosen.key !== best?.key && chosen.lift <= -NOTABLE_LIFT;
  if (!best && !weak) return null;
  return (
    <>
      {best ? (
        <p className="text-fg-muted">
          {t("publications.editor.expected.bestSlot", {
            slot: name(best),
            lift: best.lift,
            posts: hours.posts,
          })}
        </p>
      ) : null}
      {weak && chosen ? (
        <p className="text-warning">
          {t("publications.editor.expected.weakSlot", {
            slot: name(chosen),
            lift: Math.abs(chosen.lift),
          })}
        </p>
      ) : null}
    </>
  );
}

export function ExpectedReach({
  accountId,
  channelId,
  kind,
  scheduledFor,
}: {
  accountId: string;
  channelId: number;
  kind: ExpectedKind;
  /** The editor's `datetime-local` value, to warn about a weak hour. */
  scheduledFor?: string;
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
      {data.hours ? <HoursLines hours={data.hours} scheduledFor={scheduledFor} /> : null}
    </div>
  );
}
