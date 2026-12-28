"use client";

import { Mail } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirm } from "@/components/ui/confirm-dialog";
import {
  type GmailAccess,
  gmailMcpAuthorizeUrl,
  gmailMcpProblemKey,
  useDisconnectGmailMcp,
  useGmailMcp,
} from "@/lib/api/gmail-mcp";
import { useT } from "@/lib/i18n/provider";
import { translateOr } from "@/lib/i18n/translate";
import { cn } from "@/lib/utils";

const ACCESS: readonly GmailAccess[] = ["read", "write"];

/** Connect the company's Gmail for the Agent (F24). Hidden while the account
 *  can't have it. What the Agent does with the mail is said right above the
 *  button: Google asks for it there, and not only in the privacy policy. */
export function GmailMcpCard({ accountId }: { accountId: string }) {
  const t = useT();
  const confirm = useConfirm();
  const status = useGmailMcp(accountId);
  const disconnect = useDisconnectGmailMcp(accountId);
  const [picked, setPicked] = useState<GmailAccess | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [going, setGoing] = useState(false);

  const data = status.data;
  if (!data || (!data.available && !data.connected)) return null;

  const access = picked ?? data.access ?? "read";
  const revoked = data.problem === "revoked";
  // Connected and nothing to change: only what it does and how to leave.
  const canConnect = data.available && (!data.connected || revoked || access !== data.access);

  async function connect() {
    setProblem(null);
    setGoing(true);
    try {
      window.location.assign(await gmailMcpAuthorizeUrl(accountId, access));
    } catch (err) {
      setGoing(false);
      setProblem(gmailMcpProblemKey(err));
    }
  }

  async function leave() {
    const sure = await confirm({
      title: t("gmailMcp.disconnectTitle"),
      message: t("gmailMcp.disconnectConfirm"),
      confirmLabel: t("gmailMcp.disconnect"),
    });
    if (!sure) return;
    setProblem(null);
    disconnect.mutate(undefined, {
      onSuccess: () => setPicked(null),
      onError: (err) => setProblem(gmailMcpProblemKey(err)),
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Mail className="h-4 w-4" aria-hidden />
          {t("gmailMcp.title")}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-fg-muted">{t("gmailMcp.intro")}</p>
        {data.connected ? (
          <p>{t("gmailMcp.connectedAs", { email: data.email ?? "Gmail" })}</p>
        ) : null}
        {revoked || !data.available ? (
          <p role="alert" className="text-danger">
            {t(data.available ? "gmailMcp.revoked" : "gmailMcp.notInPlan")}
          </p>
        ) : null}

        {data.available ? (
          <fieldset className="space-y-2">
            <legend className="mb-2 font-medium text-fg">{t("gmailMcp.accessTitle")}</legend>
            {ACCESS.map((option) => (
              <label
                key={option}
                className={cn(
                  "flex cursor-pointer items-start gap-3 rounded-control border border-glass px-3 py-2.5 hover:bg-hover-glass",
                  access === option && "bg-focused",
                )}
              >
                <input
                  type="radio"
                  name="gmail-access"
                  className="mt-1"
                  checked={access === option}
                  onChange={() => setPicked(option)}
                />
                <span className="min-w-0">
                  <span className="block text-fg">{t(`gmailMcp.access.${option}`)}</span>
                  <span className="block text-xs text-fg-muted">
                    {t(`gmailMcp.accessHint.${option}`)}
                  </span>
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}

        {canConnect ? (
          <>
            <p className="text-xs text-fg-muted">{t("gmailMcp.disclosure")}</p>
            <p>{t("gmailMcp.tickBox")}</p>
          </>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {canConnect ? (
            <Button type="button" size="sm" onClick={connect} loading={going}>
              {t(data.connected ? "gmailMcp.reconnect" : "gmailMcp.connect")}
            </Button>
          ) : null}
          {data.connected ? (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              loading={disconnect.isPending}
              onClick={leave}
            >
              {t("gmailMcp.disconnect")}
            </Button>
          ) : null}
        </div>
        {problem ? (
          <p role="alert" className="text-danger">
            {translateOr(t, problem, t("gmailMcp.problems.failed"))}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
