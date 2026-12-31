"use client";

import { useEffect, useRef } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import {
  type NotificationSettings,
  useConnectTelegram,
  useDisconnectTelegram,
  useNotificationSettings,
} from "@/lib/api/notifications";
import { useT } from "@/lib/i18n/provider";

/** What a link lasts: `CODE_SECONDS` in app/domains/notifications/telegram.py. */
const LINK_MS = 15 * 60_000;

/**
 * Connects the person's own Telegram to the installation's notices bot. The
 * link opens the bot there, and pressing «Iniciar» in Telegram connects it.
 */
export function TelegramNotice({
  accountId,
  settings,
}: {
  accountId: string;
  settings: NotificationSettings;
}) {
  const t = useT();
  const connect = useConnectTelegram(accountId);
  const disconnect = useDisconnectTelegram(accountId);
  const { reset } = connect;
  const connected = settings.telegram_connected;
  const link = connect.data?.url;
  const linkRef = useRef<HTMLAnchorElement>(null);

  // That press happens in Telegram: ask until it shows here.
  useNotificationSettings(accountId, link && !connected ? 3_000 : false);

  useEffect(() => {
    if (!link) return;
    linkRef.current?.focus();
    // Used, or past its time, the link is no good any more.
    const timer = setTimeout(reset, connected ? 0 : LINK_MS);
    return () => clearTimeout(timer);
  }, [link, connected, reset]);

  return (
    <div className="space-y-4">
      <p aria-live="polite" className="text-sm text-fg-muted">
        {connected
          ? t("settingsNotif.telegramConnected")
          : link
            ? t("settingsNotif.telegramPress")
            : t("settingsNotif.telegramIntro")}
      </p>
      {connect.isError || disconnect.isError ? (
        <p role="alert" className="text-sm text-danger">
          {t("settingsNotif.telegramFailed")}
        </p>
      ) : null}
      {connected ? (
        <Button
          variant="secondary"
          onClick={() => disconnect.mutate()}
          loading={disconnect.isPending}
        >
          {t("settingsNotif.telegramDisconnect")}
        </Button>
      ) : link ? (
        <a
          ref={linkRef}
          href={link}
          target="_blank"
          rel="noreferrer"
          className={buttonVariants()}
        >
          {t("settingsNotif.telegramOpen")}
        </a>
      ) : (
        <Button onClick={() => connect.mutate()} loading={connect.isPending}>
          {t("settingsNotif.telegramConnect")}
        </Button>
      )}
    </div>
  );
}
