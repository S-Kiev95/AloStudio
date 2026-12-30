"use client";

import { CreditCard } from "lucide-react";

import { CardTitle } from "@/components/ui/card";
import { useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import {
  META_PAYMENT_GUIDE_URL,
  META_PAYMENT_METHODS_URL,
  META_WHATSAPP_RATES_URL,
} from "@/lib/meta-billing";

const LINKS: { href: string; label: MessageKey }[] = [
  { href: META_PAYMENT_METHODS_URL, label: "settingsInboxes.payment.add" },
  { href: META_PAYMENT_GUIDE_URL, label: "settingsInboxes.payment.guide" },
  { href: META_WHATSAPP_RATES_URL, label: "settingsInboxes.payment.rates" },
];

/** Who pays for WhatsApp, said before Meta holds the first message back.
 *  Always shown: AloStudio doesn't ask Meta whether it has a payment method. */
export function WhatsappPaymentNotice() {
  const t = useT();
  return (
    <div className="space-y-2">
      <CardTitle className="flex items-center gap-2">
        <CreditCard className="h-4 w-4 shrink-0" aria-hidden />
        {t("settingsInboxes.payment.title")}
      </CardTitle>
      <p className="text-sm text-fg-muted">{t("settingsInboxes.payment.body")}</p>
      <p className="text-sm text-fg">{t("settingsInboxes.payment.todo")}</p>
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {LINKS.map(({ href, label }) => (
          <li key={href}>
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-block py-1 text-sm text-lit underline underline-offset-2"
            >
              {t(label)}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
