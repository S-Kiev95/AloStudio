"use client";

import { Bot } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { useAllToAi, useStartAllToAi } from "@/lib/api/all-to-ai";
import { useIsAccountAdmin } from "@/lib/api/profile";
import { useT } from "@/lib/i18n/provider";

/** «Pasar todas a la IA», above the list. Only for administrators, and only
 *  when an inbox has an AI that answers. */
export function AllToAi({ accountId }: { accountId: string }) {
  const isAdmin = useIsAccountAdmin(accountId);
  return isAdmin ? <AllToAiButton accountId={accountId} /> : null;
}

function AllToAiButton({ accountId }: { accountId: string }) {
  const t = useT();
  const confirm = useConfirm();
  const status = useAllToAi(accountId);
  const start = useStartAllToAi(accountId);
  const data = status.data;
  if (!data?.available) return null;

  const run = data.run;
  const running = run?.running ?? false;

  async function handOver() {
    const accepted = await confirm({
      message: t("conversations.list.allToAi.confirm", { count: data!.pending }),
      confirmLabel: t("conversations.list.allToAi.button"),
      destructive: false,
    });
    if (accepted) start.mutate();
  }

  return (
    <div className="space-y-1">
      <Button
        size="sm"
        variant="secondary"
        className="w-full"
        disabled={running || start.isPending || data.pending === 0}
        onClick={handOver}
      >
        <Bot className="h-3.5 w-3.5" aria-hidden />
        {running
          ? t("conversations.list.allToAi.running", {
              done: run!.done + run!.failed,
              total: run!.total,
            })
          : data.pending === 0
            ? t("conversations.list.allToAi.none")
            : t("conversations.list.allToAi.buttonCount", { count: data.pending })}
      </Button>
      {start.isError || (!running && run && run.failed > 0) ? (
        <p role="alert" className="text-xs text-danger">
          {start.isError
            ? start.error.message
            : t("conversations.list.allToAi.failed", { count: run!.failed })}
        </p>
      ) : null}
    </div>
  );
}
