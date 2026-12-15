"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import { ThemeProvider } from "next-themes";
import { useEffect, useState, type ReactNode } from "react";

import { ConfirmDialogProvider } from "@/components/ui/confirm-dialog";
import type { Locale } from "@/lib/i18n/config";
import type { Messages } from "@/lib/i18n/messages/es";
import { I18nProvider } from "@/lib/i18n/provider";
import { makeQueryClient } from "@/lib/query";
import { listenForClientErrors } from "@/lib/report-error";
import { listenForBorderGlow, listenForSpecularLight } from "@/lib/specular-light";

/**
 * App-wide client providers. TanStack Query holds all server state;
 * next-themes drives the light/dark `.dark` class (system-aware); the
 * interface language comes from the server (cookie or browser).
 */
export function Providers({
  locale,
  messages,
  children,
}: {
  locale: Locale;
  /** The page's dictionary when it is not Spanish. */
  messages?: Messages;
  children: ReactNode;
}) {
  const [queryClient] = useState(makeQueryClient);
  useEffect(() => listenForClientErrors(), []);
  useEffect(() => listenForSpecularLight(), []);
  useEffect(() => listenForBorderGlow(), []);

  return (
    <ThemeProvider attribute="class" defaultTheme="dark" enableSystem>
      <QueryClientProvider client={queryClient}>
        <I18nProvider locale={locale} messages={messages}>
          <ConfirmDialogProvider>{children}</ConfirmDialogProvider>
        </I18nProvider>
        {process.env.NODE_ENV === "development" ? (
          <ReactQueryDevtools initialIsOpen={false} />
        ) : null}
      </QueryClientProvider>
    </ThemeProvider>
  );
}
