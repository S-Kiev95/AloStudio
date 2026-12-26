"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { connectGmailMcp, gmailMcpAccount, gmailMcpProblemKey } from "@/lib/api/gmail-mcp";
import { useT } from "@/lib/i18n/provider";
import { translateOr } from "@/lib/i18n/translate";

/** Google sends the administrator back here after the consent screen (F24).
 *  The code goes to the backend, then they return to Integrations. */
function Exchange() {
  const t = useT();
  const router = useRouter();
  const params = useSearchParams();
  const [problem, setProblem] = useState<string | null>(null);
  // The code works once: never post it twice (React may run effects twice).
  const sent = useRef(false);

  const code = params.get("code");
  const state = params.get("state");
  const accountId = gmailMcpAccount(state);
  const back = accountId ? `/accounts/${accountId}/settings/integrations` : "/accounts";

  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    if (!code || !state || !accountId) {
      setProblem("gmailMcp.problems.cancelled");
      return;
    }
    connectGmailMcp(accountId, { code, state }).then(
      () => router.replace(back),
      (err: unknown) => setProblem(gmailMcpProblemKey(err)),
    );
  }, [code, state, accountId, back, router]);

  return (
    <div className="mx-auto max-w-md space-y-4 p-8">
      <h1 className="text-xl font-medium text-fg">{t("gmailMcp.title")}</h1>
      {problem ? (
        <>
          <p role="alert" className="text-sm text-danger">
            {translateOr(t, problem, t("gmailMcp.problems.failed"))}
          </p>
          <Link href={back} className="text-sm text-info hover:underline">
            {t("gmailMcp.back")}
          </Link>
        </>
      ) : (
        <p className="text-sm text-fg-muted">{t("gmailMcp.connecting")}</p>
      )}
    </div>
  );
}

export default function GmailCallbackPage() {
  return (
    <Suspense>
      <Exchange />
    </Suspense>
  );
}
