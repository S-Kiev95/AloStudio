"use client";

/* What just arrived, bottom-right: a customer's message or a notification,
 * with the icon of the network it came in on. Fed by the cable
 * (`lib/realtime/use-cable.ts`); a click on «Ver» opens the conversation. */

import { Bell, Globe, Mail, MessageSquare, Phone, Webhook } from "lucide-react";
import { useRouter } from "next/navigation";
import { create } from "zustand";

import {
  type IconComponent,
  Instagram,
  Messenger,
  Telegram,
  WhatsApp,
} from "@/components/ui/brand-icons";
import SwipeToast from "@/components/ui/swipe-toast";
import { useInboxes } from "@/lib/api/inboxes";
import { useT } from "@/lib/i18n/provider";

export type LiveToast = {
  id: string;
  inboxId: number | null;
  title: string;
  description: string;
  href: string | null;
};

const MAX_SHOWN = 3;

type Store = {
  toasts: LiveToast[];
  push: (toast: LiveToast) => void;
  remove: (id: string) => void;
};

export const useLiveToasts = create<Store>((set) => ({
  toasts: [],
  // The same id twice (a message and its notification) shows once; past
  // three, the oldest goes.
  push: (toast) =>
    set((s) =>
      s.toasts.some((x) => x.id === toast.id)
        ? s
        : { toasts: [...s.toasts, toast].slice(-MAX_SHOWN) },
    ),
  remove: (id) => set((s) => ({ toasts: s.toasts.filter((x) => x.id !== id) })),
}));

export function pushLiveToast(toast: LiveToast) {
  useLiveToasts.getState().push(toast);
}

export const CHANNEL_ICON: Record<string, IconComponent> = {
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

export function LiveToasts({ accountId }: { accountId: string }) {
  const toasts = useLiveToasts((s) => s.toasts);
  return toasts.length === 0 ? null : <Stack accountId={accountId} toasts={toasts} />;
}

function Stack({ accountId, toasts }: { accountId: string; toasts: LiveToast[] }) {
  const remove = useLiveToasts((s) => s.remove);
  const { data: inboxes } = useInboxes(accountId);
  const router = useRouter();
  const t = useT();

  return (
    <div className="live-toasts" aria-label={t("notifications.title")}>
      {toasts.map((toast) => {
        const channel = inboxes?.find((i) => i.id === toast.inboxId)?.channel_type;
        const Icon = (channel && CHANNEL_ICON[channel]) || Bell;
        return (
          <SwipeToast
            key={toast.id}
            inline
            title={toast.title}
            description={toast.description}
            icon={<Icon aria-hidden />}
            actionLabel={toast.href ? t("notifications.live.view") : ""}
            onAction={() => toast.href && router.push(toast.href)}
            onClose={() => remove(toast.id)}
            background="var(--surface)"
            color="var(--fg)"
            fuseColor="var(--primary)"
            duration={6000}
            closeButton
            closeLabel={t("notifications.live.close")}
          />
        );
      })}
    </div>
  );
}
