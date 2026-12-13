"use client";

import Link from "next/link";
import { Plus, Send, X } from "lucide-react";
import { useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import {
  questionsText,
  useSendWhatsappForm,
  useWhatsappForms,
} from "@/lib/api/whatsapp-forms";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/** Pick a form and send it in the open WhatsApp chat. Forms are written on
 *  their own page: they take more than a question. */
export function FormPicker({
  accountId,
  displayId,
  onClose,
  channel = "whatsapp",
}: {
  accountId: string;
  displayId: number;
  onClose: () => void;
  /** F21: on Instagram the form goes as a link to AloStudio. */
  channel?: "whatsapp" | "instagram";
}) {
  const t = useT();
  const formsQ = useWhatsappForms(accountId);
  const send = useSendWhatsappForm(accountId, displayId, channel);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const forms = formsQ.data ?? [];

  async function submit() {
    if (selected == null) return;
    setError(null);
    try {
      await send.mutateAsync(selected);
      onClose();
    } catch (err) {
      setError((err as Error).message || t("whatsappForms.sendError"));
    }
  }

  return (
    <div
      role="region"
      aria-label={t("whatsappForms.pickerTitle")}
      className="mb-3 space-y-3 rounded-lg border border-glass bg-surface-2 p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-fg">{t("whatsappForms.pickerTitle")}</span>
        <button
          type="button"
          aria-label={t("whatsappForms.closeAria")}
          onClick={onClose}
          className="relative rounded p-1 text-fg-muted after:absolute after:-inset-2 after:content-[''] hover:bg-hover-glass hover:text-fg"
        >
          <X className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>

      {formsQ.isLoading ? (
        <p className="text-xs text-fg-muted">{t("whatsappForms.loading")}</p>
      ) : (
        <>
          {forms.length === 0 ? (
            <p className="text-xs text-fg-muted">{t("whatsappForms.empty")}</p>
          ) : (
            <ul
              className="max-h-56 space-y-1 overflow-y-auto"
              aria-label={t("whatsappForms.choose")}
            >
              {forms.map((f) => {
                const on = selected === f.id;
                return (
                  <li key={f.id}>
                    <label
                      className={cn(
                        "flex cursor-pointer items-start gap-2.5 rounded-md border px-2 py-1.5",
                        on ? "border-neon bg-focused" : "border-transparent hover:bg-hover-glass",
                      )}
                    >
                      <input
                        type="radio"
                        name="whatsapp-form"
                        className="mt-1"
                        checked={on}
                        onChange={() => setSelected(f.id)}
                        aria-label={f.title}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm text-fg">{f.title}</span>
                        <span className="block truncate text-xs text-fg-muted">
                          {questionsText(f, t)}
                        </span>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
          <p className="text-xs text-fg-muted">
            {channel === "instagram"
              ? t("instagram.webForm.sendingNote")
              : t("whatsappForms.sendingNote")}
          </p>
          {error ? (
            <p role="alert" className="text-xs text-danger">
              {error}
            </p>
          ) : null}
          <div className="flex items-center justify-between gap-2">
            <Link
              href={`/accounts/${accountId}/forms`}
              className={buttonVariants({ size: "sm", variant: "ghost" })}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden />
              {t("whatsappForms.new")}
            </Link>
            <Button
              type="button"
              size="sm"
              loading={send.isPending}
              disabled={selected == null}
              onClick={() => void submit()}
            >
              <Send className="h-3.5 w-3.5" aria-hidden />
              {t("whatsappForms.send")}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
