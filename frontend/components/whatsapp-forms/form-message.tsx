"use client";

import { ClipboardList } from "lucide-react";

import type { Message } from "@/lib/api/conversations";
import type { FormResponseAttrs, WhatsappFormAttrs } from "@/lib/api/whatsapp-forms";
import { useT } from "@/lib/i18n/provider";

/** A form sent in the chat, or what a contact sent back, as the bubble's
 *  body (instead of the plain-text summary in `content`). */
export function FormMessage({ message }: { message: Message }) {
  const t = useT();
  const attrs = message.content_attributes ?? {};
  const form = attrs.whatsapp_form as WhatsappFormAttrs | undefined;
  const response = attrs.form_response as FormResponseAttrs | undefined;

  if (form?.cta) {
    return (
      <div className="space-y-2" data-testid="whatsapp-form-message">
        <p className="flex items-center gap-1.5 text-xs font-semibold opacity-85">
          <ClipboardList className="h-3.5 w-3.5" aria-hidden />
          {t("whatsappForms.bubbleLabel")}
        </p>
        {form.title ? <p className="font-semibold">{form.title}</p> : null}
        <p className="whitespace-pre-wrap break-words">{form.body || message.content}</p>
        <p className="rounded-lg bg-black/10 px-3 py-1.5 text-center">{form.cta}</p>
      </div>
    );
  }
  if (response) {
    return (
      <div className="space-y-1.5" data-testid="form-response-message">
        <p className="flex items-center gap-1.5 text-xs font-semibold opacity-85">
          <ClipboardList className="h-3.5 w-3.5" aria-hidden />
          {t("whatsappForms.responseLabel")}
        </p>
        {response.title ? <p className="font-semibold">{response.title}</p> : null}
        <dl className="space-y-1">
          {(response.items ?? []).map((item, i) => (
            <div key={i}>
              <dt className="text-xs opacity-85">{item.label}</dt>
              <dd className="whitespace-pre-wrap break-words">{item.value}</dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }
  return null;
}

/** Whether the message is a form or what a contact sent back. */
export function isFormMessage(message: Message): boolean {
  const attrs = message.content_attributes ?? {};
  return Boolean(attrs.whatsapp_form || attrs.form_response);
}
