"use client";

import { Check } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type NotifyFailure,
  type RaffleDetail,
  type RaffleEntry,
  useDiscardWinner,
  useNotifyWinner,
} from "@/lib/api/raffles";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const FAILURES: Record<NotifyFailure, MessageKey> = {
  public: "raffles.publicFailed",
  private: "raffles.privateFailed",
  private_expired: "raffles.privateExpired",
};

/** One winner: check the comment, then tell them or discard them. */
export function WinnerCard({
  accountId,
  raffle,
  entry,
}: {
  accountId: string;
  raffle: RaffleDetail;
  entry: RaffleEntry;
}) {
  const t = useT();
  const notify = useNotifyWinner(accountId, raffle.id);
  const discard = useDiscardWinner(accountId, raffle.id);
  const [doing, setDoing] = useState<"notify" | "discard" | null>(null);
  const [publicMessage, setPublicMessage] = useState(() =>
    t("raffles.publicDefault", { user: entry.username ?? "", prize: raffle.prize }),
  );
  const [privateMessage, setPrivateMessage] = useState(() =>
    t("raffles.privateDefault", { title: raffle.title, prize: raffle.prize }),
  );
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<string[]>([]);

  const told = Boolean(entry.public_replied_at || entry.private_replied_at);
  const canPublic = !entry.public_replied_at;
  const canPrivate = !entry.private_replied_at && entry.can_write_privately;
  const somethingToSend =
    (canPublic && publicMessage.trim() !== "") || (canPrivate && privateMessage.trim() !== "");

  async function onNotify() {
    setErrors([]);
    try {
      const res = await notify.mutateAsync({
        entryId: entry.id,
        publicMessage: canPublic ? publicMessage.trim() : "",
        privateMessage: canPrivate ? privateMessage.trim() : "",
      });
      if (res.failed.length > 0) setErrors(res.failed.map((f) => t(FAILURES[f])));
      else setDoing(null);
    } catch (err) {
      setErrors([(err as Error).message || t("raffles.notifyError")]);
    }
  }

  async function onDiscard() {
    setErrors([]);
    try {
      await discard.mutateAsync({ entryId: entry.id, reason });
    } catch (err) {
      setErrors([(err as Error).message || t("raffles.discardError")]);
    }
  }

  return (
    <article className="space-y-3 rounded-md border border-glass bg-surface p-4">
      <div>
        <h3 className="text-base font-semibold text-fg">@{entry.username ?? "—"}</h3>
        <p className="break-words text-sm text-fg-muted">{entry.text}</p>
      </div>

      {told ? (
        <ul className="space-y-1 text-sm text-fg">
          {entry.public_replied_at ? (
            <li className="flex items-center gap-1.5">
              <Check className="h-4 w-4 text-success" aria-hidden />
              {t("raffles.publicSent")}
            </li>
          ) : null}
          {entry.private_replied_at ? (
            <li className="flex items-center gap-1.5">
              <Check className="h-4 w-4 text-success" aria-hidden />
              {t("raffles.privateSent")}
            </li>
          ) : null}
        </ul>
      ) : null}
      {errors.map((message) => (
        <p key={message} role="alert" className="text-sm text-danger">
          {message}
        </p>
      ))}

      {doing === "notify" ? (
        <div className="space-y-3">
          {canPublic ? (
            <div className="space-y-1.5">
              <Label htmlFor={`raffle-public-${entry.id}`}>{t("raffles.publicMessage")}</Label>
              <Textarea
                id={`raffle-public-${entry.id}`}
                rows={2}
                maxLength={1000}
                value={publicMessage}
                onChange={(e) => setPublicMessage(e.target.value)}
              />
            </div>
          ) : null}
          {canPrivate ? (
            <div className="space-y-1.5">
              <Label htmlFor={`raffle-private-${entry.id}`}>{t("raffles.privateMessage")}</Label>
              <Textarea
                id={`raffle-private-${entry.id}`}
                rows={3}
                maxLength={1000}
                value={privateMessage}
                onChange={(e) => setPrivateMessage(e.target.value)}
              />
            </div>
          ) : entry.private_replied_at ? null : (
            <p className="text-sm text-fg-muted">{t("raffles.privateExpired")}</p>
          )}
          <p className="text-xs text-fg-muted">{t("raffles.notifyHint")}</p>
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setDoing(null)}>
              {t("whatsapp.common.cancel")}
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={!somethingToSend}
              loading={notify.isPending}
              onClick={() => void onNotify()}
            >
              {t("raffles.send")}
            </Button>
          </div>
        </div>
      ) : doing === "discard" ? (
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor={`raffle-reason-${entry.id}`}>{t("raffles.discardReason")}</Label>
            <Input
              id={`raffle-reason-${entry.id}`}
              value={reason}
              maxLength={300}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setDoing(null)}>
              {t("whatsapp.common.cancel")}
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={reason.trim() === ""}
              loading={discard.isPending}
              onClick={() => void onDiscard()}
            >
              {t("raffles.discardConfirm")}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {canPublic || canPrivate ? (
            <Button type="button" size="sm" onClick={() => setDoing("notify")}>
              {t("raffles.notify")}
            </Button>
          ) : null}
          {told ? null : (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => setDoing("discard")}
            >
              {t("raffles.discard")}
            </Button>
          )}
        </div>
      )}
    </article>
  );
}
