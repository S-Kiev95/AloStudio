"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Facebook, Instagram } from "@/components/ui/brand-icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import {
  startOAuth,
  useInstagramConnectOptions,
  useInstagramInboxes,
} from "@/lib/api/instagram";
import { usePublicInstallation } from "@/lib/api/installation";

import type { ConnectFlow } from "@/lib/inboxes/instagram-capabilities";

import { ConnectCapabilitiesDialog } from "./connect-capabilities-dialog";
import { ConnectedChannelCard } from "./connected-channel-card";
import { ManualConnectForm } from "./manual-connect-form";
import { useT } from "@/lib/i18n/provider";
import type { Translate } from "@/lib/i18n/translate";

/** What the OAuth callback redirected back with (see the backend's
 *  `_back_to_dashboard`): `ig=connected|reconnected` + `ig_login` +
 *  `ig_user`, or `ig_error=<mensaje>`. */
function outcomeMessage(
  ig: string | null,
  login: string | null,
  user: string | null,
  t: Translate,
): string | null {
  if (ig !== "connected" && ig !== "reconnected") return null;
  const flow = login === "instagram" ? "Instagram Login" : "Facebook Login"; // i18n-ignore
  // Meta doesn't always hand back the handle; say "Cuenta" when it didn't.
  const who = user ? `@${user}` : t("shell.account");
  return ig === "reconnected"
    ? t("instagram.connect.reconnectedVia", { who, flow })
    : t("instagram.connect.connectedVia", { who, flow });
}

export function InstagramConnection({ accountId }: { accountId: string }) {
  const t = useT();
  const inboxes = useInstagramInboxes(accountId);
  const installation = usePublicInstallation();
  const multitenant = Boolean(installation.data?.multitenant);
  const connectOptions = useInstagramConnectOptions(accountId);
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [showManual, setShowManual] = useState(false);
  const [oauthError, setOauthError] = useState<string | null>(
    searchParams.get("ig_error"),
  );
  const [oauthSuccess] = useState<string | null>(
    outcomeMessage(
      searchParams.get("ig"),
      searchParams.get("ig_login"),
      searchParams.get("ig_user"),
      t,
    ),
  );

  // Keep the banner but drop the params, so a refresh (or a shared link)
  // doesn't replay a result from a connection that already happened.
  useEffect(() => {
    if (searchParams.has("ig") || searchParams.has("ig_error")) {
      router.replace(pathname, { scroll: false });
    }
  }, [searchParams, router, pathname]);

  // The two flows differ in what they can do afterwards, and none of it
  // was visible before connecting — so the button opens the comparison
  // and the dialog starts the handshake.
  const [pendingFlow, setPendingFlow] = useState<ConnectFlow["id"] | null>(
    null,
  );
  const [starting, setStarting] = useState(false);

  async function connect(flow: ConnectFlow["id"]) {
    setOauthError(null);
    setStarting(true);
    try {
      await startOAuth(accountId, flow);
    } catch (e) {
      // The backend names the missing settings; guessing on its behalf
      // sent the admin looking in the wrong place.
      setOauthError(
        (e as { message?: string })?.message ??
          t("publications.channels.connectStartFailed"),
      );
      setPendingFlow(null);
    } finally {
      setStarting(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* Outcome of the OAuth round-trip */}
      {oauthSuccess ? (
        <p
          role="status"
          className="rounded-md border border-success/30 bg-success/5 px-3 py-2 text-sm text-success"
        >
          {oauthSuccess}
        </p>
      ) : null}

      {/* Connected channels */}
      <Card>
        <CardHeader>
          <CardTitle>{t("instagram.connect.connectedAccounts")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {inboxes.isLoading ? (
            <p className="text-sm text-fg-muted">{t("common.loading")}</p>
          ) : inboxes.isError ? (
            <ErrorState
              bare
              className="items-start"
              message={t("instagram.connect.loadFailed")}
            />
          ) : (inboxes.data?.length ?? 0) === 0 ? (
            <p className="text-sm text-fg-muted">
              {t("instagram.connect.none")}
            </p>
          ) : (
            inboxes.data?.map((ib) => (
              <ConnectedChannelCard
                key={ib.id}
                accountId={accountId}
                inbox={ib}
              />
            ))
          )}
        </CardContent>
      </Card>

      {/* Connect new */}
      <Card>
        <CardHeader>
          <CardTitle>{t("instagram.connect.connectAccount")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {oauthError ? (
            <p role="alert" className="text-sm text-danger">
              {oauthError}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => setPendingFlow("facebook")}>
              <Facebook mono className="h-4 w-4" aria-hidden />
              Facebook Login
            </Button>
            {/* Hidden when this installation's Meta app has no Instagram
                Login (newer apps only offer the Facebook-login setup). */}
            {connectOptions.data?.instagram_login ? (
              <Button
                variant="ghost"
                className="btn-instagram-brand text-white hover:bg-transparent hover:text-white"
                onClick={() => setPendingFlow("instagram")}
              >
                <Instagram mono className="h-4 w-4" aria-hidden />
                Instagram Login
              </Button>
            ) : null}
          </div>
          <p className="text-xs text-fg-muted">
            {t("instagram.connect.beforeMeta")}
          </p>

          {!multitenant ? (
            <div className="border-t border-border pt-4">
              <button
                type="button"
                onClick={() => setShowManual((v) => !v)}
                className="text-sm text-info hover:underline"
              >
                {showManual ? t("instagram.comments.hide") : t("instagram.connect.advanced")}
              </button>
              {showManual ? (
                <div className="mt-3">
                  <ManualConnectForm accountId={accountId} />
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      <ConnectCapabilitiesDialog
        flowId={pendingFlow}
        open={pendingFlow !== null}
        onClose={() => setPendingFlow(null)}
        onConfirm={connect}
        pending={starting}
      />
    </div>
  );
}
