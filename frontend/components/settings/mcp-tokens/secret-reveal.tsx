"use client";

import { Button } from "@/components/ui/button";
import { KeyReveal } from "@/components/ui/key-reveal";
import { useT } from "@/lib/i18n/provider";

/**
 * One-time secret reveal — the freshly-minted token, masked, with a copy
 * button. The dashboard displays this only after create/rotate; once dismissed
 * the value is unreachable.
 */
export function SecretReveal({
  token,
  onDismiss,
}: {
  token: string;
  onDismiss: () => void;
}) {
  const t = useT();

  return (
    <div className="space-y-3 rounded-md border border-warning bg-surface-2 p-4">
      <div>
        <p className="text-sm font-medium text-fg">{t("settingsMcp.saveNow")}</p>
        <p className="text-xs text-fg-muted">
          {t("settingsMcp.shownOnce")}
        </p>
      </div>
      <KeyReveal label="Token" value={token} /> {/* i18n-ignore */}
      <div className="flex justify-end">
        <Button size="sm" variant="ghost" onClick={onDismiss}>
          {t("actions.close")}
        </Button>
      </div>
    </div>
  );
}
