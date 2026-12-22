"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import {
  type AutomationRuleInput,
  useAutomationRule,
  useUpdateAutomationRule,
} from "@/lib/api/automation-rules";

import { AutomationRuleForm } from "./automation-rule-form";
import { useT } from "@/lib/i18n/provider";

export function AutomationRuleDetailView({
  accountId,
  ruleId,
}: {
  accountId: string;
  ruleId: number;
}) {
  const t = useT();
  const router = useRouter();
  const { data: rule, isLoading, isError } = useAutomationRule(accountId, ruleId);
  const update = useUpdateAutomationRule(accountId);

  async function handleUpdate(input: AutomationRuleInput) {
    await update.mutateAsync({ id: ruleId, patch: input });
  }

  return (
    <div className="max-w-3xl space-y-4">
      <Link
        href={`/accounts/${accountId}/settings/automation`}
        className="inline-flex items-center gap-1 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("settingsAutomation.back")}
      </Link>
      {isLoading ? (
        <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
      ) : isError || !rule ? (
        <ErrorState
          bare
          className="items-center p-8 text-center"
          message={t("settingsAutomation.loadFailed")}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>{rule.name}</CardTitle>
          </CardHeader>
          <CardContent>
            <AutomationRuleForm
              initial={rule}
              submitting={update.isPending}
              onSubmit={handleUpdate}
              onCancel={() =>
                router.push(`/accounts/${accountId}/settings/automation`)
              }
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
