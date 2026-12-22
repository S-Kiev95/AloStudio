"use client";

import { QueryClientContext } from "@tanstack/react-query";
import { AlertCircle, RefreshCw } from "lucide-react";
import { type ReactNode, useContext, useState } from "react";

import { Button } from "@/components/ui/button";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/**
 * Shared error surface with a Reintentar action. Keeps failed data states
 * honest instead of rendering fake zeros or misleading empty states.
 *
 * Without `onRetry` the button asks again for whatever failed to load on
 * the screen, so a view only has to say what is missing. `bare` is the same
 * without its own card, for a place that already sits in one.
 */
export function ErrorState({
  message,
  onRetry,
  retrying = false,
  compact = false,
  bare = false,
  className,
}: {
  message: ReactNode;
  onRetry?: () => void;
  retrying?: boolean;
  compact?: boolean;
  bare?: boolean;
  className?: string;
}) {
  const t = useT();
  const client = useContext(QueryClientContext);
  const [asking, setAsking] = useState(false);

  async function refetchFailed() {
    setAsking(true);
    await client?.refetchQueries({
      type: "active",
      predicate: (query) => query.state.status === "error",
    });
    setAsking(false);
  }

  const retry = onRetry ?? (client ? () => void refetchFailed() : undefined);

  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col",
        bare
          ? "gap-2.5"
          : "glass-card items-center justify-center rounded-md border-danger/35 text-center",
        bare ? null : compact ? "gap-2.5 px-3 py-4" : "gap-3 px-5 py-8",
        className,
      )}
    >
      {bare ? (
        <p className={cn("text-pretty text-danger", compact ? "text-xs" : "text-sm")}>{message}</p>
      ) : (
        <div className="flex items-center justify-center gap-2 text-danger">
          <AlertCircle className={cn("shrink-0", compact ? "h-4 w-4" : "h-5 w-5")} aria-hidden />
          <p className={cn("text-pretty", compact ? "text-xs" : "text-sm")}>{message}</p>
        </div>
      )}
      {retry ? (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          loading={retrying || asking}
          onClick={retry}
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden />
          {t("actions.retry")}
        </Button>
      ) : null}
    </div>
  );
}
