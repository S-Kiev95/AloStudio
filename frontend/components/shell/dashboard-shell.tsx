"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { SubscriptionGate } from "@/components/billing/subscription-gate";
import { NeonWordmark } from "@/components/brand/neon-wordmark";
import { CallDock } from "@/components/calls/call-dock";
import type { Profile } from "@/lib/auth/profile";
import { useHasWhatsappInbox } from "@/lib/api/inboxes";
import { saveLocaleIfMissing } from "@/lib/api/profile";
import { isLocale, type Locale } from "@/lib/i18n/config";
import { useLocale, useSwitchLocale, useT } from "@/lib/i18n/provider";
import type { MessageKey } from "@/lib/i18n/translate";
import { useCable } from "@/lib/realtime/use-cable";

import { AccountSwitcher } from "./account-switcher";
import { AgentMenu } from "./agent-menu";
import { AppTour, FirstVisit } from "./app-tour";
import { activeNavItemKey, NAV_ITEMS, navHref } from "./nav";
import { NotificationBell } from "./notification-bell";
import { PageSignContext } from "./page-header";
import { SidebarNav } from "./sidebar-nav";
import { MenuToggle, StaggeredMenu } from "./staggered-menu";
import { HelpButton } from "./help-button";
import { LiveToasts } from "./live-toasts";
import { ThemeToggle } from "./theme-toggle";

function Brand({
  href,
  onClick,
  collapsed = false,
}: {
  href: string;
  onClick?: () => void;
  collapsed?: boolean;
}) {
  return (
    <NeonWordmark
      href={href}
      onClick={onClick}
      collapsed={collapsed}
      className="rounded-sm text-[36px]"
    />
  );
}

function resolveDefaultSign(pathname: string, accountId: string): MessageKey {
  const base = `/accounts/${accountId}`;
  if (
    pathname === `${base}/notifications` ||
    pathname.startsWith(`${base}/notifications/`)
  ) {
    return "nav.notifications";
  }
  const activeKey = activeNavItemKey(pathname, accountId);
  if (activeKey) {
    const matched = NAV_ITEMS.find((item) => item.key === activeKey);
    if (matched) return matched.label;
  }
  return "nav.home";
}

export function DashboardShell({
  accountId,
  profile,
  children,
}: {
  accountId: string;
  profile: Profile;
  children: ReactNode;
}) {
  const pathname = usePathname() ?? "";
  const [menuOpen, setMenuOpen] = useState(false);
  const menuToggleRef = useRef<HTMLButtonElement>(null);
  const closeMenu = useCallback(() => setMenuOpen(false), []);
  const [customSign, setCustomSign] = useState<string | null>(null);

  // The tour: on its own the first time, then from the user menu.
  const [touring, setTouring] = useState(false);
  const [firstVisit, setFirstVisit] = useState(profile.tourPending);
  const startTour = useCallback(() => setTouring(true), []);
  const endTour = () => {
    setTouring(false);
    setMenuOpen(false);
    setFirstVisit(false);
  };

  // The language saved in the profile wins over this browser's cookie, so
  // a choice made on another device applies here after signing in.
  const locale = useLocale();
  const switchLocale = useSwitchLocale();
  useEffect(() => {
    if (isLocale(profile.locale) && profile.locale !== locale) {
      switchLocale(profile.locale);
    }
  }, [profile.locale, locale, switchLocale]);
  useSaveFirstLocale(!isLocale(profile.locale), locale);

  useCable({
    pubsubToken: profile.pubsubToken,
    userId: profile.id,
    accountId,
  });

  const signCtx = useMemo(() => ({ setSignTitle: setCustomSign }), []);
  const t = useT();
  const hasWhatsapp = useHasWhatsappInbox(accountId);
  const currentAccount = profile.accounts.find((a) => String(a.id) === accountId);
  const isAdmin =
    currentAccount?.role === 1 || currentAccount?.role === "administrator";
  const hiddenNavKeys: string[] = [];
  if (!hasWhatsapp) hiddenNavKeys.push("whatsapp");
  if (!isAdmin) hiddenNavKeys.push("costs", "flows");
  const signTitle = customSign ?? t(resolveDefaultSign(pathname, accountId));
  const homeHref = navHref(accountId, "");

  return (
    <PageSignContext.Provider value={signCtx}>
      <div className="flex min-h-dvh gap-3 p-2 text-fg lg:p-3">
        {/* Navigation: the staggered menu, opened from the bar's «Menú»
            toggle on every screen size. */}
        <StaggeredMenu
          open={menuOpen}
          onClose={closeMenu}
          returnFocusRef={menuToggleRef}
          header={<Brand href={homeHref} onClick={closeMenu} />}
        >
          <SidebarNav
            accountId={accountId}
            hiddenKeys={hiddenNavKeys}
            onNavigate={closeMenu}
            staggered
          />
          {/* On phones, account switcher & theme toggle live here so the
              topbar keeps generous room for the glowing neon page sign. */}
          <div className="flex items-center gap-2 border-t border-glass px-3 py-3 sm:hidden">
            <div className="min-w-0 flex-1">
              <AccountSwitcher
                accountId={accountId}
                accounts={profile.accounts}
                placement="up"
                fullWidth
                onSelect={closeMenu}
              />
            </div>
            <ThemeToggle />
          </div>
        </StaggeredMenu>

        {/* Work glass panel */}
        <div className="glass-panel glass-work-canvas flex min-w-0 flex-1 flex-col rounded-panel">
          {/* view-transition-name makes the bar its own stacking layer, so its
              menus (account, notifications, user) can only rise as high as the
              bar itself: z-[35] keeps them above the page's own layers (up to
              z-30) and below the menu (z-40) and dialogs (z-50). */}
          <header className="vt-topbar relative z-[35] flex h-16 shrink-0 items-center gap-2 border-b border-glass px-3 sm:gap-3 sm:px-4 lg:h-20 lg:px-6">
            <span data-tour="menu" className="shrink-0">
              <MenuToggle
                open={menuOpen}
                onClick={() => setMenuOpen((v) => !v)}
                buttonRef={menuToggleRef}
              />
            </span>

            <div className="neon-sign min-w-0 flex-1 overflow-visible">
              {/* Glow overflows freely (DESIGN.md); on phones we move Theme and
                  AccountSwitcher into the drawer so the full title reads cleanly. */}
              <h1 className="whitespace-nowrap text-[22px] leading-[1.15] max-sm:-m-2 max-sm:overflow-hidden max-sm:text-ellipsis max-sm:p-2 max-sm:text-[clamp(17px,5.2vw,22px)] sm:text-[26px] lg:text-[34px]">
                {signTitle}
              </h1>
            </div>

            <div className="ml-auto flex shrink-0 items-center gap-1 sm:gap-2">
              <HelpButton accountId={accountId} />
              <div className="hidden sm:flex sm:items-center">
                <ThemeToggle />
              </div>
              <NotificationBell accountId={accountId} />
              <span className="mx-0.5 hidden h-5 w-px bg-glass sm:block" aria-hidden />
              <div className="hidden sm:block">
                <AccountSwitcher
                  accountId={accountId}
                  accounts={profile.accounts}
                />
              </div>
              <AgentMenu
                name={profile.name}
                email={profile.email}
                avatarUrl={profile.avatarUrl}
                onTour={startTour}
              />
            </div>
          </header>

          <main id="main-content" className="flex-1 p-4 sm:p-5 lg:p-6">
            <SubscriptionGate accountId={accountId}>
              {firstVisit && pathname === homeHref ? <FirstVisit onStart={startTour} /> : null}
              {children}
            </SubscriptionGate>
          </main>
        </div>
      </div>
      {/* WhatsApp calls ringing in my inboxes, and the one I am on (F7). */}
      {hasWhatsapp ? <CallDock accountId={accountId} /> : null}
      {/* A customer's message or a notification, as it arrives. */}
      <LiveToasts accountId={accountId} />
      {touring ? (
        <AppTour
          accountId={accountId}
          name={profile.name}
          isAdmin={isAdmin}
          first={firstVisit}
          onMenu={setMenuOpen}
          onClose={endTour}
        />
      ) : null}
    </PageSignContext.Provider>
  );
}

/**
 * Someone who never picked a language in their profile is seeing the one
 * from the sign-in switcher or their browser. Save it, once: the backend
 * writes their mail and notifications in the profile's language, and
 * without this they'd get Spanish while reading the app in another one.
 */
function useSaveFirstLocale(missing: boolean, locale: Locale) {
  const saved = useRef(false);
  useEffect(() => {
    if (!missing || saved.current) return;
    saved.current = true;
    void saveLocaleIfMissing(locale);
  }, [missing, locale]);
}
