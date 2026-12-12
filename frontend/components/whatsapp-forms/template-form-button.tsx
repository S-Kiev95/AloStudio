"use client";

import { Label } from "@/components/ui/label";
import { selectClassName } from "@/components/ui/select";
import { useWhatsappForms } from "@/lib/api/whatsapp-forms";
import { useT } from "@/lib/i18n/provider";

/** The form a template's FLOW button opens. Saving the template publishes
 *  that form on Meta. A template that already has one (edited from Meta)
 *  keeps it until another form is chosen. */
export function TemplateFormButtonField({
  accountId,
  idx,
  formId,
  hasMetaFlow,
  onChange,
}: {
  accountId: string;
  idx: number;
  formId: number | null | undefined;
  hasMetaFlow: boolean;
  onChange: (formId: number | null) => void;
}) {
  const t = useT();
  const formsQ = useWhatsappForms(accountId);
  const forms = formsQ.data ?? [];
  const id = `wa-tpl-btn-form-${idx}`;

  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{t("whatsapp.templates.flowFormLabel")}</Label>
      <select
        id={id}
        className={selectClassName()}
        value={formId != null ? String(formId) : ""}
        onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      >
        <option value="">
          {hasMetaFlow
            ? t("whatsapp.templates.flowFormExisting")
            : t("whatsapp.templates.flowFormNone")}
        </option>
        {forms.map((f) => (
          <option key={f.id} value={f.id}>
            {f.title}
          </option>
        ))}
      </select>
      <p className="text-[11px] text-fg-muted">
        {!formsQ.isLoading && forms.length === 0
          ? t("whatsapp.templates.flowNoForms")
          : t("whatsapp.templates.flowHint")}
      </p>
    </div>
  );
}
