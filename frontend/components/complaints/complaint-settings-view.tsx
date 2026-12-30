"use client";

import { MessageSquareWarning } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { selectClassName } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  ASK_FOR_MAX,
  complaintProblemKey,
  ID_LABEL_MAX,
  RULES_MAX,
  useComplaintSettings,
  useSaveComplaintSettings,
} from "@/lib/api/complaints";
import { useCustomAttributes } from "@/lib/api/custom-attributes";
import { useT } from "@/lib/i18n/provider";
import { translateOr } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

/** Ajustes → Reclamos: whether the AIs take complaints, what they ask to
 *  identify the customer, and what the business accepts. */
export function ComplaintSettingsView({ accountId }: { accountId: string }) {
  const t = useT();
  const settings = useComplaintSettings(accountId);
  const save = useSaveComplaintSettings(accountId);
  const attributes = useCustomAttributes(accountId, "contact_attribute");
  const [enabled, setEnabled] = useState(false);
  const [idLabel, setIdLabel] = useState("");
  const [idField, setIdField] = useState("");
  const [askFor, setAskFor] = useState("");
  const [rules, setRules] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    const data = settings.data;
    if (!data) return;
    setEnabled(data.enabled);
    setIdLabel(data.id_label);
    setIdField(data.id_field ?? "");
    setAskFor(data.ask_for);
    setRules(data.rules);
  }, [settings.data]);

  function edited() {
    setSaved(false);
  }

  async function submit() {
    edited();
    try {
      await save.mutateAsync({
        enabled,
        id_label: idLabel,
        id_field: idField || null,
        ask_for: askFor,
        rules,
      });
      setSaved(true);
    } catch {
      // shown below from save.error
    }
  }

  const fieldOptions = [
    { value: "", label: t("complaints.settings.idFieldNone") },
    { value: "email", label: t("complaints.settings.idFieldEmail") },
    { value: "phone", label: t("complaints.settings.idFieldPhone") },
    ...(attributes.data ?? []).map((a) => ({
      value: `attr:${a.attribute_key}`,
      label: a.attribute_display_name,
    })),
  ];
  // A saved attribute that no longer exists still shows, so saving keeps it.
  if (idField && !fieldOptions.some((o) => o.value === idField)) {
    fieldOptions.push({ value: idField, label: idField });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <MessageSquareWarning className="h-4 w-4 text-fg-muted" aria-hidden />
          {t("complaints.settings.title")}
        </CardTitle>
        <p className="mt-1 text-sm text-fg-muted">{t("complaints.settings.intro")}</p>
      </CardHeader>
      <CardContent className="space-y-5">
        {settings.isLoading ? (
          <p className="text-sm text-fg-muted">{t("common.loading")}</p>
        ) : (
          <>
            <label className="flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 accent-neon"
                checked={enabled}
                onChange={() => {
                  edited();
                  setEnabled((v) => !v);
                }}
              />
              <span>
                <span className="block text-sm font-medium text-fg">{t("complaints.settings.enabled")}</span>
                <span className="block text-xs text-fg-muted">{t("complaints.settings.enabledHint")}</span>
              </span>
            </label>

            <div className="grid gap-4 border-t border-glass pt-4 sm:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-fg">{t("complaints.settings.idLabel")}</span>
                <Input
                  value={idLabel}
                  maxLength={ID_LABEL_MAX}
                  placeholder={t("complaints.settings.idLabelDefault")}
                  className="placeholder-shown:text-ellipsis"
                  onChange={(e) => {
                    edited();
                    setIdLabel(e.target.value);
                  }}
                />
                <span className="block text-xs text-fg-muted">{t("complaints.settings.idLabelHint")}</span>
              </label>
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-fg">{t("complaints.settings.idField")}</span>
                <select
                  value={idField}
                  onChange={(e) => {
                    edited();
                    setIdField(e.target.value);
                  }}
                  className={cn(selectClassName(), "w-full")}
                >
                  {fieldOptions.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
                <span className="block text-xs text-fg-muted">{t("complaints.settings.idFieldHint")}</span>
              </label>
            </div>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-fg">{t("complaints.settings.askFor")}</span>
              <Textarea
                rows={2}
                value={askFor}
                maxLength={ASK_FOR_MAX}
                onChange={(e) => {
                  edited();
                  setAskFor(e.target.value);
                }}
              />
              <span className="block text-xs text-fg-muted">{t("complaints.settings.askForHint")}</span>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-fg">{t("complaints.settings.rules")}</span>
              <Textarea
                rows={5}
                value={rules}
                maxLength={RULES_MAX}
                onChange={(e) => {
                  edited();
                  setRules(e.target.value);
                }}
              />
              <span className="block text-xs text-fg-muted">{t("complaints.settings.rulesHint")}</span>
            </label>

            {settings.data && !settings.data.assessment_available ? (
              <p className="rounded-lg bg-warning/10 px-3 py-2 text-xs text-fg">{t("complaints.settings.noOpenai")}</p>
            ) : null}

            <div className="flex flex-wrap items-center gap-3">
              <Button size="sm" onClick={() => void submit()} loading={save.isPending}>
                {t("complaints.settings.save")}
              </Button>
              {saved ? (
                <span role="status" className="text-sm text-success">
                  {t("complaints.settings.saved")}
                </span>
              ) : null}
              {save.error ? (
                <span role="alert" className="text-sm text-danger">
                  {translateOr(t, complaintProblemKey(save.error), t("complaints.problems.failed"))}
                </span>
              ) : null}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
