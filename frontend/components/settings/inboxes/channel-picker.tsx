"use client";

import {
  ArrowLeft,
  Globe,
  Mail,
  MessageSquare,
  Phone,
  Webhook,
} from "lucide-react";
import Link from "next/link";

import {
  Gmail,
  type IconComponent,
  Instagram,
  Messenger,
  Telegram,
  WhatsApp,
} from "@/components/ui/brand-icons";
import { usePlanAllows } from "@/lib/api/billing";
import { CHANNEL_CATALOG, channelKey } from "@/lib/inboxes/channel-catalog";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";

const ICON: Record<string, IconComponent> = {
  telegram: Telegram,
  whatsapp: WhatsApp,
  sms: MessageSquare,
  twilio_sms: Phone,
  email: Mail,
  gmail: Gmail,
  web_widget: Globe,
  api: Webhook,
  facebook: Messenger,
  instagram: Instagram,
};

export function ChannelPicker({ accountId }: { accountId: string }) {
  const t = useT();
  const plan = usePlanAllows(accountId);
  return (
    <div className="space-y-4">
      <div>
        <Link
          href={`/accounts/${accountId}/settings/inboxes`}
          className="inline-flex items-center gap-1 text-sm text-fg-muted hover:text-fg"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden />
          {t("actions.back")}
        </Link>
        <h2 className="mt-2 text-xl font-medium text-fg">{t("settingsInboxes.chooseChannel")}</h2>
        <p className="text-sm text-fg-muted">
          {t("settingsInboxes.chooseChannelHint")}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {CHANNEL_CATALOG.map((c) => {
          const Icon = ICON[channelKey(c)] ?? ICON[c.type] ?? Webhook;
          if (!plan.channel(c.type)) {
            // Not in the plan (F2): shown dimmed, with where to get it.
            return (
              <div
                key={channelKey(c)}
                aria-disabled="true"
                className="flex flex-col gap-2 rounded-md border border-glass bg-surface p-4 opacity-60"
              >
                <span className="grid h-10 w-10 place-items-center rounded-md bg-focused text-fg-muted">
                  <Icon className="h-5 w-5" aria-hidden />
                </span>
                <span className="font-medium text-fg">{t(c.label as MessageKey)}</span>
                <span className="text-xs text-fg-muted">
                  {t("billing.notInPlan")}{" "}
                  <Link href={`/accounts/${accountId}/settings/billing`} className="text-info underline">
                    {t("billing.seePlans")}
                  </Link>
                </span>
              </div>
            );
          }
          return (
            <Link
              key={channelKey(c)}
              href={`/accounts/${accountId}/settings/inboxes/new/${channelKey(c)}`}
              className="glass-card glass-card-interactive flex flex-col gap-2 rounded-md p-4 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon"
            >
              <span className="grid h-10 w-10 place-items-center rounded-md bg-focused text-lit">
                <Icon className="h-5 w-5" aria-hidden />
              </span>
              <span className="font-medium text-fg">{t(c.label as MessageKey)}</span>
              <span className="text-xs text-fg-muted">{t(c.blurb as MessageKey)}</span>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
