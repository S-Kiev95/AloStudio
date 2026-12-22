"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import {
  type MacroInput,
  useMacro,
  useUpdateMacro,
} from "@/lib/api/macros";

import { MacroForm } from "./macro-form";
import { useT } from "@/lib/i18n/provider";

export function MacroDetailView({
  accountId,
  macroId,
}: {
  accountId: string;
  macroId: number;
}) {
  const t = useT();
  const router = useRouter();
  const { data: macro, isLoading, isError } = useMacro(accountId, macroId);
  const update = useUpdateMacro(accountId);

  async function handleUpdate(input: MacroInput) {
    await update.mutateAsync({ id: macroId, patch: input });
  }

  return (
    <div className="max-w-3xl space-y-4">
      <Link
        href={`/accounts/${accountId}/settings/macros`}
        className="inline-flex items-center gap-1 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        {t("settingsMacros.back")}
      </Link>
      {isLoading ? (
        <p className="p-8 text-center text-sm text-fg-muted">{t("common.loading")}</p>
      ) : isError || !macro ? (
        <ErrorState
          bare
          className="items-center p-8 text-center"
          message={t("settingsMacros.loadFailed")}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>{macro.name}</CardTitle>
          </CardHeader>
          <CardContent>
            <MacroForm
              initial={macro}
              submitting={update.isPending}
              onSubmit={handleUpdate}
              onCancel={() =>
                router.push(`/accounts/${accountId}/settings/macros`)
              }
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
