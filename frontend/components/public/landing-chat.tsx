"use client";

import { MessageCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";

type ChatWindow = Window & { AloStudioChat?: { open?: () => void; close?: () => void } };

/** Our own chat on the landing page, with the same script a customer pastes
 *  in theirs, and a button that opens it: right away, or as soon as the
 *  script is there. */
export function LandingChat({ token, label, hint }: { token: string; label: string; hint: string }) {
  const [failed, setFailed] = useState(false);
  const wanted = useRef(false);

  useEffect(() => {
    const script = document.createElement("script");
    script.src = `/widget/${token}/chat.js`;
    script.async = true;
    script.onload = () => {
      if (wanted.current) (window as ChatWindow).AloStudioChat?.open?.();
    };
    script.onerror = () => setFailed(true);
    document.body.appendChild(script);
    return () => {
      // The panel and the sign-in are the same page to the browser: the
      // button stays on the landing.
      script.onload = script.onerror = null;
      script.remove();
      const win = window as ChatWindow;
      win.AloStudioChat?.close?.();
      document.getElementById("alostudio-chat")?.remove();
      delete win.AloStudioChat;
    };
  }, [token]);

  if (failed) return null;
  return (
    <div className="mt-10">
      <Button
        variant="primary"
        className="h-11 px-7 text-sm"
        onClick={() => {
          wanted.current = true;
          (window as ChatWindow).AloStudioChat?.open?.();
        }}
      >
        <MessageCircle className="h-4 w-4" aria-hidden />
        {label}
      </Button>
      <p className="mt-3 max-w-[52ch] text-xs leading-relaxed text-fg-muted">{hint}</p>
    </div>
  );
}
