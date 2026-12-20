"use client";

import { Bot } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { useAllToAi, useStartAllToAi } from "@/lib/api/all-to-ai";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useT } from "@/lib/i18n/provider";

/** Every open conversation to the AI in one go (Ajustes → Derivación). Only
 *  for administrators, and only when an inbox has an AI that answers. */
export function AllToAi({ accountId }: { accountId: string }) {
  const isAdmin = useIsAccountAdmin(accountId);
  return isAdmin ? <AllToAiCard accountId={accountId} /> : null;
}

function AllToAiCard({ accountId }: { accountId: string }) {
  const t = useT();
  const confirm = useConfirm();
  const status = useAllToAi(accountId);
  const start = useStartAllToAi(accountId);
  const data = status.data;
  if (!data?.available) return null;

  const { pending, run } = data;
  const running = run?.running ?? false;
  const failed = !running && run ? run.failed : 0;

  async function handOver() {
    const accepted = await confirm({
      message: t("handoff.allToAi.confirm", { count: pending }),
      confirmLabel: t("handoff.allToAi.button"),
      destructive: false,
    });
    if (accepted) start.mutate();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Bot className="h-4 w-4 text-fg-muted" aria-hidden />
          {t("handoff.allToAi.title")}
        </CardTitle>
        <p className="mt-1 text-sm text-fg-muted">{t("handoff.allToAi.hint")}</p>
      </CardHeader>
      <CardContent>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            size="sm"
            loading={running || start.isPending}
            disabled={pending === 0}
            onClick={() => void handOver()}
          >
            {t("handoff.allToAi.button")}
          </Button>
          {start.isError || failed > 0 ? (
            <span role="alert" className="text-sm text-danger">
              {start.isError ? start.error.message : t("handoff.allToAi.failed", { count: failed })}
            </span>
          ) : running ? (
            <span role="status" className="text-sm text-fg-muted">
              {t("handoff.allToAi.running", { done: run!.done + run!.failed, total: run!.total })}
            </span>
          ) : pending === 0 ? (
            <span role="status" className="text-sm text-fg-muted">
              {t("handoff.allToAi.none")}
            </span>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
