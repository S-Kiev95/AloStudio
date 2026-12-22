"use client";

import { MessageCircle } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";

type ChatWindow = Window & { AloStudioChat?: { open?: () => void; close?: () => void } };

/** Our own chat on the landing page, with the same script a customer pastes
 *  in theirs, and a button that opens it. Nothing shows until it loads. */
export function LandingChat({ token, label, hint }: { token: string; label: string; hint: string }) {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const script = document.createElement("script");
    script.src = `/widget/${token}/chat.js`;
    script.async = true;
    script.onload = () => setReady(Boolean((window as ChatWindow).AloStudioChat?.open));
    document.body.appendChild(script);
    return () => {
      // The panel and the sign-in are the same page to the browser: the
      // button stays on the landing.
      script.onload = null;
      script.remove();
      const win = window as ChatWindow;
      win.AloStudioChat?.close?.();
      document.getElementById("alostudio-chat")?.remove();
      delete win.AloStudioChat;
    };
  }, [token]);

  if (!ready) return null;
  return (
    <div className="mt-10">
      <Button
        variant="primary"
        className="h-11 px-7 text-sm"
        onClick={() => (window as ChatWindow).AloStudioChat?.open?.()}
      >
        <MessageCircle className="h-4 w-4" aria-hidden />
        {label}
      </Button>
      <p className="mt-3 max-w-[52ch] text-xs leading-relaxed text-fg-muted">{hint}</p>
    </div>
  );
}
