"use client";

import { useEffect, useRef, useState } from "react";

import { useT } from "@/lib/i18n/provider";
import { tellChat } from "@/lib/web-chat/google";

/**
 * Google's answer about a visitor of a website chat. This is the window the
 * chat opened: it tells it who they are and closes itself.
 */
export function ChatExchange({ code, state }: { code: string | null; state: string | null }) {
  const t = useT();
  const [lost, setLost] = useState(false);
  // The code works once: never post it twice (React may run effects twice).
  const sent = useRef(false);

  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    (async () => {
      let proof: string | null = null;
      if (code) {
        const res = await fetch("/api/auth/google/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, state }),
        }).catch(() => null);
        const body = await res?.json().catch(() => null);
        if (res?.ok && typeof body?.proof === "string") proof = body.proof;
      }
      if (tellChat(proof)) window.close();
      // Still here: opened without a chat behind, or the browser kept it.
      setLost(true);
    })();
  }, [code, state]);

  return (
    <div className="space-y-3 text-center">
      <h1 className="text-lg font-semibold">{t("authCallback.chatTitle")}</h1>
      {lost ? (
        <p role="status" className="text-sm text-fg-muted">
          {t("authCallback.chatLost")}
        </p>
      ) : null}
    </div>
  );
}
