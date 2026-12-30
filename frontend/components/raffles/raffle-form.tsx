"use client";

import { useState } from "react";

import { PostGrid } from "@/components/instagram/post-grid";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useInboxes } from "@/lib/api/inboxes";
import { useCreateRaffle } from "@/lib/api/raffles";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

export const MAX_WINNERS = 10;

/** A new raffle: the post people comment on, the prize, the terms and when
 *  it closes. */
export function RaffleForm({
  accountId,
  onCreated,
  onCancel,
}: {
  accountId: string;
  onCreated: () => void;
  onCancel: () => void;
}) {
  const t = useT();
  const inboxes = useInboxes(accountId);
  const instagram = (inboxes.data ?? []).filter((i) => i.channel_type === "Channel::Instagram");
  const [pickedInbox, setPickedInbox] = useState<number | null>(null);
  const inboxId = pickedInbox ?? instagram[0]?.id ?? null;
  const create = useCreateRaffle(accountId);

  const [mediaId, setMediaId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [prize, setPrize] = useState("");
  const [terms, setTerms] = useState(() => t("raffles.termsDefault"));
  const [keyword, setKeyword] = useState("");
  const [winners, setWinners] = useState("1");
  const [closesAt, setClosesAt] = useState("");
  const [error, setError] = useState<string | null>(null);

  const count = Number(winners);
  const ready =
    inboxId != null &&
    mediaId != null &&
    title.trim() !== "" &&
    prize.trim() !== "" &&
    terms.trim() !== "" &&
    closesAt !== "" &&
    Number.isInteger(count) &&
    count >= 1 &&
    count <= MAX_WINNERS;

  async function submit() {
    if (!ready || inboxId == null || mediaId == null) return;
    setError(null);
    try {
      await create.mutateAsync({
        inbox_id: inboxId,
        ig_media_id: mediaId,
        title,
        prize,
        terms,
        keyword: keyword.trim() || undefined,
        winners: count,
        closes_at: new Date(closesAt).toISOString(),
      });
      onCreated();
    } catch (err) {
      setError((err as Error).message || t("raffles.saveError"));
    }
  }

  if (inboxes.isSuccess && instagram.length === 0) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-fg-muted">{t("raffles.noInstagram")}</p>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          {t("whatsapp.common.cancel")}
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {instagram.length > 1 ? (
        <div className="space-y-1.5">
          <Label htmlFor="raffle-inbox">{t("raffles.account")}</Label>
          <Select
            id="raffle-inbox"
            value={inboxId ?? ""}
            onChange={(e) => {
              setPickedInbox(Number(e.target.value));
              setMediaId(null);
            }}
          >
            {instagram.map((i) => (
              <option key={i.id} value={i.id}>
                {i.name}
              </option>
            ))}
          </Select>
        </div>
      ) : null}

      <fieldset className="space-y-1.5">
        <legend className="text-sm font-medium text-fg">{t("raffles.post")}</legend>
        <PostGrid
          accountId={accountId}
          inboxId={inboxId}
          value={mediaId}
          onChange={setMediaId}
          className="sm:grid-cols-5"
        />
      </fieldset>

      <div className="space-y-1.5">
        <Label htmlFor="raffle-title">{t("raffles.name")}</Label>
        <Input
          id="raffle-title"
          value={title}
          maxLength={120}
          onChange={(e) => setTitle(e.target.value)}
          placeholder={t("raffles.namePlaceholder")}
        />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="raffle-prize">{t("raffles.prize")}</Label>
        <Input
          id="raffle-prize"
          value={prize}
          maxLength={1000}
          onChange={(e) => setPrize(e.target.value)}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="raffle-closes">{t("raffles.closesAt")}</Label>
          <Input
            id="raffle-closes"
            type="datetime-local"
            value={closesAt}
            onChange={(e) => setClosesAt(e.target.value)}
            className="tabular-nums"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="raffle-winners">{t("raffles.winnersCount")}</Label>
          <Input
            id="raffle-winners"
            type="number"
            min={1}
            max={MAX_WINNERS}
            value={winners}
            onChange={(e) => setWinners(e.target.value)}
          />
        </div>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="raffle-keyword">{t("raffles.keyword")}</Label>
        <Input
          id="raffle-keyword"
          value={keyword}
          maxLength={64}
          onChange={(e) => setKeyword(e.target.value)}
        />
        <p className="text-xs text-fg-muted">{t("raffles.keywordHint")}</p>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="raffle-terms">{t("raffles.terms")}</Label>
        <Textarea
          id="raffle-terms"
          rows={6}
          value={terms}
          maxLength={5000}
          onChange={(e) => setTerms(e.target.value)}
        />
        <p className="text-xs text-fg-muted">{t("raffles.termsHint")}</p>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          {t("whatsapp.common.cancel")}
        </Button>
        <Button
          type="button"
          size="sm"
          disabled={!ready}
          loading={create.isPending}
          onClick={() => void submit()}
        >
          {t("raffles.create")}
        </Button>
      </div>
    </div>
  );
}
