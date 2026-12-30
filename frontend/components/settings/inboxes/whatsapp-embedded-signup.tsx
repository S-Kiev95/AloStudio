"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { CopyField } from "@/components/settings/oauth-apps/copy-field";
import { WhatsApp } from "@/components/ui/brand-icons";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/errors";
import { clientT } from "@/lib/i18n/client-t";
import { useT } from "@/lib/i18n/provider";
import {
  useConnectWhatsappEmbeddedSignup,
  useWhatsappEmbeddedSignup,
} from "@/lib/api/inboxes";

import { WhatsappPaymentNotice } from "./whatsapp-payment-notice";

const SDK_URL = "https://connect.facebook.net/es_LA/sdk.js";
// Any https host of facebook.com. The whole origin has to match: an address
// that only starts or ends with that name is not Meta.
const META_ORIGIN = /^https:\/\/([a-z0-9-]+\.)*facebook\.com$/;
// Lets the business bring the number it uses on the WhatsApp Business app
// (it scans a QR and keeps using the phone). Meta then names only the WABA.
const COEXISTENCE_FEATURE = "whatsapp_business_app_onboarding";
const COEXISTENCE_FINISH = "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING";

export type FBLoginResponse = {
  authResponse?: {
    code?: string;
  } | null;
};

export type FBSDK = {
  init: (params: {
    appId: string;
    version: string;
    xfbml: boolean;
  }) => void;
  login: (
    callback: (response: FBLoginResponse) => void,
    options: {
      config_id: string;
      response_type: "code";
      override_default_response_type: true;
      extras: {
        setup: Record<string, never>;
        featureType: typeof COEXISTENCE_FEATURE;
        sessionInfoVersion: "3";
      };
    },
  ) => void;
};

declare global {
  interface Window {
    FB?: FBSDK;
    fbAsyncInit?: () => void;
  }
}

function ensureFacebookSdk(): Promise<FBSDK> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Sin ventana"));
  }
  let script = document.querySelector<HTMLScriptElement>(
    `script[src="${SDK_URL}"]`,
  );
  if (!script) {
    script = document.createElement("script");
    script.src = SDK_URL;
    script.async = true;
    script.defer = true;
    document.head.appendChild(script);
  }
  if (window.FB) {
    return Promise.resolve(window.FB);
  }
  return new Promise<FBSDK>((resolve, reject) => {
    const prev = window.fbAsyncInit;
    window.fbAsyncInit = () => {
      prev?.();
      if (window.FB) resolve(window.FB);
    };
    script!.addEventListener("load", () => {
      if (window.FB) resolve(window.FB);
    });
    script!.addEventListener("error", () => {
      reject(new Error(clientT()("settingsInboxes.embedded.sdkFailed")));
    });
  });
}

type EmbeddedSignupMessage = {
  type?: string;
  event?: string;
  data?: {
    phone_number_id?: string;
    waba_id?: string;
    // What version 5 of the window sends instead of `waba_id`: the same ids.
    messaging_account_ids?: string[];
    error_message?: string;
    error_code?: number;
    session_id?: string;
    timestamp?: string;
  };
};

/** What Meta's support asks for, one per line under Meta's own names. */
function supportDetails(data: EmbeddedSignupMessage["data"]): string {
  return (["error_code", "session_id", "timestamp"] as const)
    .filter((name) => data?.[name])
    .map((name) => `${name}: ${data?.[name]}`)
    .join("\n");
}

export function WhatsappEmbeddedSignup({
  accountId,
  onlyWhenReady = false,
  showManualHint = false,
}: {
  accountId: string;
  onlyWhenReady?: boolean;
  showManualHint?: boolean;
}) {
  const t = useT();
  const router = useRouter();
  const info = useWhatsappEmbeddedSignup(accountId);
  const connect = useConnectWhatsappEmbeddedSignup(accountId);

  const [starting, setStarting] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<{
    text: string;
    /** Only on an error Meta reported; empty if it came without details. */
    support?: string;
  } | null>(null);

  const codeRef = useRef<string | null>(null);
  const idsRef = useRef<{ waba_id: string; phone_number_id?: string } | null>(
    null,
  );
  // While Meta's window is open its code can still come.
  const windowOpenRef = useRef(false);
  const completingRef = useRef(false);

  const tryComplete = useCallback(async () => {
    const code = codeRef.current;
    const ids = idsRef.current;
    if (!ids || completingRef.current) return;
    if (!code) {
      // Closed with the X on Meta's last screen: the number comes all the
      // same, the code only with its last button.
      if (!windowOpenRef.current) {
        setError({ text: t("settingsInboxes.embedded.unfinished") });
      }
      return;
    }
    completingRef.current = true;
    setStarting(false);
    setConnecting(true);
    setError(null);
    try {
      const result = await connect.mutateAsync({
        code,
        waba_id: ids.waba_id,
        ...(ids.phone_number_id ? { phone_number_id: ids.phone_number_id } : {}),
      });
      router.push(`/accounts/${accountId}/settings/inboxes/${result.inbox.id}`);
    } catch (err) {
      setError({
        text:
          err instanceof ApiError
            ? err.message
            : t("settingsInboxes.embedded.connectFailed"),
      });
      codeRef.current = null;
      idsRef.current = null;
    } finally {
      setConnecting(false);
      completingRef.current = false;
    }
  }, [accountId, connect, router, t]);

  useEffect(() => {
    function onMessage(ev: MessageEvent) {
      if (!META_ORIGIN.test(ev.origin)) return;
      let payload: unknown = ev.data;
      if (typeof payload === "string") {
        try {
          payload = JSON.parse(payload);
        } catch {
          return;
        }
      }
      if (!payload || typeof payload !== "object") return;
      const msg = payload as EmbeddedSignupMessage;
      if (msg.type !== "WA_EMBEDDED_SIGNUP") return;

      if (typeof msg.event === "string" && msg.event.startsWith("FINISH")) {
        const phoneNumberId = msg.data?.phone_number_id;
        const wabaId =
          msg.data?.waba_id || msg.data?.messaging_account_ids?.[0];
        // A WhatsApp Business app number: Meta names only the WABA and
        // the server finds its number.
        if (wabaId && (phoneNumberId || msg.event === COEXISTENCE_FINISH)) {
          idsRef.current = phoneNumberId
            ? { waba_id: String(wabaId), phone_number_id: String(phoneNumberId) }
            : { waba_id: String(wabaId) };
          void tryComplete();
        } else {
          setError({ text: t("settingsInboxes.embedded.noNumber") });
          setStarting(false);
        }
        return;
      }

      if (msg.event === "CANCEL") {
        // Closing the window after an error Meta reported: that error says
        // more, and carries what its support asks for.
        setError((shown) =>
          shown?.support === undefined
            ? { text: t("settingsInboxes.embedded.cancelled") }
            : shown,
        );
        setStarting(false);
        codeRef.current = null;
        idsRef.current = null;
        return;
      }

      if (msg.event === "ERROR") {
        setError({
          text:
            msg.data?.error_message || t("settingsInboxes.embedded.metaFailed"),
          support: supportDetails(msg.data),
        });
        setStarting(false);
        codeRef.current = null;
        idsRef.current = null;
      }
    }

    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [tryComplete, t]);

  if (onlyWhenReady && !info.data?.ready) {
    return null;
  }

  const ready = Boolean(info.data?.ready);
  const missing = info.data?.missing ?? [];
  const busy = starting || connecting || connect.isPending;

  async function start() {
    if (!info.data?.ready) return;
    setError(null);
    codeRef.current = null;
    idsRef.current = null;
    completingRef.current = false;
    setStarting(true);
    try {
      const FB = await ensureFacebookSdk();
      FB.init({
        appId: info.data.app_id,
        version: info.data.graph_api_version,
        xfbml: false,
      });
      windowOpenRef.current = true;
      FB.login(
        (response) => {
          windowOpenRef.current = false;
          codeRef.current = response?.authResponse?.code || null;
          if (!codeRef.current) setStarting(false);
          void tryComplete();
        },
        {
          config_id: info.data.config_id,
          response_type: "code",
          override_default_response_type: true,
          extras: {
            setup: {},
            featureType: COEXISTENCE_FEATURE,
            sessionInfoVersion: "3",
          },
        },
      );
    } catch (err) {
      setError({
        text:
          err instanceof Error
            ? err.message
            : t("settingsInboxes.embedded.startFailed"),
      });
      setStarting(false);
    }
  }

  return (
    <div className="space-y-3 rounded-md border border-glass bg-surface p-5">
      {info.data && !info.data.ready ? (
        <p
          role="status"
          className="rounded-control border border-glass bg-surface-2 px-3 py-2 text-sm text-fg-muted"
        >
          {t("settingsInboxes.embedded.missingConfig", { fields: missing.join(", ") })}
        </p>
      ) : null}

      <div className="space-y-2">
        <p className="text-sm text-fg-muted">
          {t("settingsInboxes.embedded.intro")}
        </p>
        <p className="text-sm text-fg-muted">
          {t("settingsInboxes.embedded.coexistence")}
        </p>
        <p className="text-xs text-fg-muted">
          {t("settingsInboxes.embedded.coexistenceLimits")}
        </p>
      </div>

      <div className="rounded-control border border-glass bg-surface-2 p-4">
        <WhatsappPaymentNotice />
      </div>

      {/* Next to the button: up at the top it is off screen on a phone. */}
      {error ? (
        <div className="space-y-2 rounded-control border border-danger bg-surface-2 px-3 py-2">
          <p role="alert" className="text-sm text-danger">
            {error.text}
          </p>
          {error.support ? (
            <CopyField
              multiline
              label={t("settingsInboxes.embedded.supportData")}
              value={error.support}
            />
          ) : null}
        </div>
      ) : null}

      <Button
        type="button"
        disabled={!ready || busy}
        loading={busy}
        onClick={() => void start()}
      >
        <WhatsApp mono className="h-4 w-4" aria-hidden />
        {busy ? t("settingsInboxes.embedded.connecting") : t("settingsInboxes.embedded.connect")}
      </Button>

      {showManualHint ? (
        <p className="border-t border-glass pt-3 text-xs text-fg-muted">
          {t("settingsInboxes.embedded.manualHint")}
        </p>
      ) : null}
    </div>
  );
}
