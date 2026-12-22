"use client";

import {
  ChevronRight,
  Globe,
  Mail,
  MessageSquare,
  Phone,
  Plus,
  Trash2,
  Webhook,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import {
  type IconComponent,
  Instagram,
  Messenger,
  Telegram,
  WhatsApp,
} from "@/components/ui/brand-icons";
import { buttonVariants } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import {
  channelLabel,
  type Inbox,
  useDeleteInbox,
  useInboxes,
} from "@/lib/api/inboxes";
import { cn } from "@/lib/utils";
import { useT } from "@/lib/i18n/provider";
import { useConfirm } from "@/components/ui/confirm-dialog";

const CHANNEL_ICON: Record<string, IconComponent> = {
  "Channel::Telegram": Telegram,
  "Channel::Whatsapp": WhatsApp,
  "Channel::Sms": MessageSquare,
  "Channel::TwilioSms": Phone,
  "Channel::Email": Mail,
  "Channel::WebWidget": Globe,
  "Channel::Api": Webhook,
  "Channel::Instagram": Instagram,
  "Channel::FacebookPage": Messenger,
};

export function InboxesView({ accountId }: { accountId: string }) {
  const t = useT();
  const { data: inboxes, isLoading, isError } = useInboxes(accountId);
  const newHref = `/accounts/${accountId}/settings/inboxes/new`;

  return (
    <div className="max-w-3xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-medium text-fg">{t("settings.items.inboxes")}</h2>
          <p className="text-sm text-fg-muted">{t("settingsInboxes.subtitle")}</p>
        </div>
        <Link href={newHref} className={buttonVariants({ size: "sm" })}>
          <Plus className="h-4 w-4" aria-hidden />
          {t("settingsInboxes.addChannel")}
        </Link>
      </div>

      <div className="glass-card overflow-hidden rounded-md">
        {isLoading ? (
          <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
        ) : isError ? (
          <ErrorState
            bare
            className="items-center p-8 text-center"
            message={t("settingsHours.inboxesLoadFailed")}
          />
        ) : (inboxes?.length ?? 0) === 0 ? (
          <div className="p-8 text-center">
            <p className="text-sm text-fg-muted">{t("settingsInboxes.empty")}</p>
            <Link
              href={newHref}
              className={cn(buttonVariants({ size: "sm" }), "mt-3")}
            >
              <Plus className="h-4 w-4" aria-hidden />
              {t("settingsInboxes.addFirst")}
            </Link>
          </div>
        ) : (
          <ul className="divide-y divide-glass">
            {inboxes!.map((ix) => (
              <InboxRow key={ix.id} accountId={accountId} inbox={ix} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function InboxRow({
  accountId,
  inbox,
}: {
  accountId: string;
  inbox: Inbox;
}) {
  const confirm = useConfirm();
  const t = useT();
  const del = useDeleteInbox(accountId);
  const [error, setError] = useState<string | null>(null);
  const Icon = CHANNEL_ICON[inbox.channel_type] ?? Webhook;

  async function onDelete() {
    if (!(await confirm(t("settingsInboxes.deleteConfirm", { name: inbox.name })))) return;
    setError(null);
    try {
      await del.mutateAsync(inbox.id);
    } catch (e) {
      setError((e as { message?: string })?.message ?? t("actions.deleteFailed"));
    }
  }

  return (
    <li className="flex items-center gap-1 pr-2 transition-colors hover:bg-hover-glass">
      <Link
        href={`/accounts/${accountId}/settings/inboxes/${inbox.id}`}
        className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
      >
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-focused text-lit">
          <Icon className="h-4 w-4" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-fg">{inbox.name}</p>
          <p className="text-xs text-fg-muted">
            {channelLabel(inbox.channel_type)}
          </p>
          {error ? (
            <p role="alert" className="text-xs text-danger">
              {error}
            </p>
          ) : null}
        </div>
      </Link>
      <button
        type="button"
        aria-label={t("actions.delete")}
        title={t("actions.delete")}
        onClick={onDelete}
        disabled={del.isPending}
        className="inline-flex h-11 w-11 items-center justify-center rounded-md text-fg-muted hover:bg-surface-2 hover:text-danger disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Trash2 className="h-4 w-4" aria-hidden />
      </button>
      <ChevronRight className="h-4 w-4 shrink-0 text-fg-muted" aria-hidden />
    </li>
  );
}
