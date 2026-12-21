"use client";

import { useId, useState } from "react";

import { fromDatetimeLocalInput, toDatetimeLocalInput } from "@/components/agenda/week-utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { type Live, useCreateLive, useUpdateLive } from "@/lib/api/lives";
import {
  type Channel,
  parsePublicationError,
  type YouTubePrivacy,
} from "@/lib/api/publications";
import { useT } from "@/lib/i18n/provider";

import { channelDisplayName } from "./network-icon";
import { ThumbnailPicker, YOUTUBE_TITLE_MAX } from "./youtube-target-settings";

const PRIVACY: YouTubePrivacy[] = ["public", "unlisted", "private"];

/** Schedule a live, or change one that hasn't started. YouTube doesn't let
 *  "made for kids" change afterwards, so those choices are only asked once. */
export function LiveForm({
  accountId,
  channels,
  live,
  onDone,
  onCancel,
}: {
  accountId: string;
  channels: Channel[];
  live?: Live;
  onDone: (live: Live, warning: string | null) => void;
  onCancel: () => void;
}) {
  const t = useT();
  const id = useId();
  const [channelId, setChannelId] = useState(live?.channel_id ?? channels[0]?.id ?? 0);
  const [title, setTitle] = useState(live?.title ?? "");
  const [description, setDescription] = useState(live?.description ?? "");
  const [when, setWhen] = useState(toDatetimeLocalInput(live?.scheduled_for));
  const [privacy, setPrivacy] = useState<YouTubePrivacy>(live?.privacy_status ?? "private");
  const [madeForKids, setMadeForKids] = useState(false);
  const [autoStop, setAutoStop] = useState(true);
  const [thumbnail, setThumbnail] = useState<number | null>(null);
  const create = useCreateLive(accountId);
  const update = useUpdateLive(accountId, live?.id ?? 0);
  const failure = live ? update.error : create.error;
  const scheduledFor = fromDatetimeLocalInput(when);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!scheduledFor) return;
    const shared = {
      title: title.trim(),
      description,
      scheduled_for: scheduledFor,
      privacy_status: privacy,
    };
    if (live) {
      update.mutate(shared, { onSuccess: (saved) => onDone(saved, null) });
      return;
    }
    create.mutate(
      {
        ...shared,
        channel_id: channelId,
        made_for_kids: madeForKids,
        auto_stop: autoStop,
        thumbnail_media_id: thumbnail,
      },
      { onSuccess: (saved) => onDone(saved, saved.warning) },
    );
  }

  return (
    <form
      onSubmit={submit}
      aria-label={live ? t("lives.editTitle") : t("lives.new")}
      className="space-y-4 rounded-md border border-glass bg-surface p-5"
    >
      {!live && channels.length > 1 ? (
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-channel`}>{t("lives.channel")}</Label>
          <Select
            id={`${id}-channel`}
            className="w-full"
            value={String(channelId)}
            onChange={(e) => setChannelId(Number(e.target.value))}
          >
            {channels.map((c) => (
              <option key={c.id} value={c.id}>
                {channelDisplayName(c)}
              </option>
            ))}
          </Select>
        </div>
      ) : null}
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-title`} required>
          {t("lives.title")}
        </Label>
        <Input
          id={`${id}-title`}
          value={title}
          maxLength={YOUTUBE_TITLE_MAX}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-description`}>{t("lives.description")}</Label>
        <Textarea
          id={`${id}-description`}
          rows={3}
          maxLength={5000}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-when`} required>
            {t("lives.when")}
          </Label>
          <Input
            id={`${id}-when`}
            type="datetime-local"
            value={when}
            onChange={(e) => setWhen(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-privacy`}>{t("publications.youtube.whoCanSee")}</Label>
          <Select
            id={`${id}-privacy`}
            className="w-full"
            value={privacy}
            onChange={(e) => setPrivacy(e.target.value as YouTubePrivacy)}
          >
            {PRIVACY.map((p) => (
              <option key={p} value={p}>
                {t(`publications.youtube.privacy.${p}`)}
              </option>
            ))}
          </Select>
        </div>
      </div>
      {live ? null : (
        <>
          <ThumbnailPicker accountId={accountId} value={thumbnail} onChange={setThumbnail} />
          <label className="flex items-start gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={autoStop}
              onChange={(e) => setAutoStop(e.target.checked)}
              className="mt-1 accent-neon"
            />
            <span>
              {t("lives.autoStop")}
              <span className="block text-xs text-fg-muted">{t("lives.autoStopHelp")}</span>
            </span>
          </label>
          <label className="flex items-start gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={madeForKids}
              onChange={(e) => setMadeForKids(e.target.checked)}
              className="mt-1 accent-neon"
            />
            <span>
              {t("publications.youtube.madeForKids")}
              <span className="block text-xs text-fg-muted">{t("lives.kidsHelp")}</span>
            </span>
          </label>
        </>
      )}
      {failure ? (
        <p role="alert" className="text-sm text-danger">
          {parsePublicationError(failure).message}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onCancel}>
          {t("actions.cancel")}
        </Button>
        <Button
          type="submit"
          loading={create.isPending || update.isPending}
          disabled={!title.trim() || !scheduledFor}
        >
          {live ? t("actions.save") : t("lives.schedule")}
        </Button>
      </div>
    </form>
  );
}
