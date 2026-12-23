import { useEffect, useState } from "react";
import { useStore } from "zustand";

import type { Locale } from "@/lib/i18n/config";
import type { WebChatText } from "@/lib/i18n/web-chat";
import { chatApi } from "@/lib/web-chat/api";
import { createWebChat } from "@/lib/web-chat/chat";
import { linkPage, type PageLink } from "@/lib/web-chat/page-link";
import type { ChatSettings } from "@/lib/web-chat/settings";

import { ChatWindow } from "./chat-window";

export type VisitorChatProps = {
  token: string;
  settings: ChatSettings;
  locale: Locale;
  text: WebChatText;
};

/** The window with the visitor's own conversation in it. */
export function VisitorChat({ token, settings, locale, text }: VisitorChatProps) {
  const [chat] = useState(() => createWebChat({ api: chatApi(token), ai: settings.ai }));
  const view = useStore(chat.view);
  // Known only in the browser: whether there is a site around it.
  const [page, setPage] = useState<PageLink | null>(null);

  useEffect(() => {
    const link = linkPage(token);
    setPage(link);
    return chat.start(link);
  }, [chat, token]);

  return (
    <ChatWindow
      settings={settings}
      text={text}
      locale={locale}
      view={view}
      actions={{
        ...chat,
        verification: settings.google ? chat : { ...chat, google: undefined },
        voice: { start: chat.startCall, end: chat.endCall, rate: chat.rateCall },
        close: page?.framed ? () => page.say({ type: "close" }) : undefined,
      }}
    />
  );
}
