"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { GlassIcon } from "@/components/ui/glass-icon";
import { usePathname } from "next/navigation";

import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

import { activeNavItemKey, NAV_GROUPS, NAV_ITEMS, navHref } from "./nav";

const BY_KEY = new Map(NAV_ITEMS.map((item) => [item.key, item]));

/**
 * Main sidebar navigation (DESIGN.md Humming Sidebar Exception).
 * Tilt Neon 16px, 44px height, 10px radius. Unlit rows hum in night mode,
 * hover lights up the lettering, and the active row outlines in a lit cobalt
 * tube with ignition on arrival. Daylight drops all glows automatically.
 */
export function SidebarNav({
  accountId,
  onNavigate,
  collapsed = false,
  hiddenKeys = [],
  staggered = false,
}: {
  accountId: string;
  onNavigate?: () => void;
  collapsed?: boolean;
  /** Items this account has nothing for (WhatsApp without a WhatsApp inbox). */
  hiddenKeys?: string[];
  /** Inside the staggered menu: each row sits in a clipping wrap and rises
   *  into place when the menu opens (see staggered-menu.tsx). */
  staggered?: boolean;
}) {
  const pathname = usePathname() ?? "";
  const activeKey = activeNavItemKey(pathname, accountId);
  const t = useT();

  return (
    <nav
      className={cn(
        "flex flex-1 flex-col gap-3 overflow-y-auto overflow-x-hidden px-[10px] pb-3",
        staggered && "sm-nav",
      )}
      aria-label={t("nav.main")}
    >
      {NAV_GROUPS.map((group, i) => {
        const isLast = i === NAV_GROUPS.length - 1;
        return (
          <div
            key={group.label ?? `g${i}`}
            className={cn(
              "flex flex-col gap-1.5",
              isLast && "mt-auto pt-2",
            )}
          >
            {group.label && !collapsed ? (
              <Wrap staggered={staggered}>
                <p
                  data-sm-item={staggered ? "" : undefined}
                  className="px-[14px] pb-0.5 pt-2 text-[11px] font-medium uppercase tracking-[0.08em] text-fg-muted"
                >
                  {group.label}
                </p>
              </Wrap>
            ) : null}
            {group.keys.map((key) => {
              const item = BY_KEY.get(key);
              if (!item || hiddenKeys.includes(key)) return null;
              const href = navHref(accountId, item.segment);
              const active = activeKey === item.key;
              const Icon = item.icon;
              const label = t(item.label);
              return (
                <Wrap key={item.key} staggered={staggered} tour={item.key}>
                <Link
                  data-sm-item={staggered ? "" : undefined}
                  href={href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  aria-label={collapsed ? label : undefined}
                  title={collapsed ? label : undefined}
                  className={cn(
                    "group relative flex h-11 items-center whitespace-nowrap rounded-control font-display text-[16px] font-normal leading-none",
                    collapsed ? "justify-center px-0" : "gap-3 px-[14px]",
                    "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-neon",
                    active
                      ? "lit-tube lit-tube-ignite neon-nav-lit bg-focused dark:bg-transparent"
                      : "neon-nav hover:bg-hover-glass",
                  )}
                >
                  <GlassIcon color={item.color}>
                    <Icon
                      className="h-5 w-5 shrink-0"
                      animate={active ? "none" : "hover"}
                      aria-hidden
                    />
                  </GlassIcon>
                  {collapsed ? null : label}
                </Link>
                </Wrap>
              );
            })}
          </div>
        );
      })}
    </nav>
  );
}

/** In the staggered menu, the clipping box a row rises out of. `tour`: the
 *  name the tour of the app points at it by (app-tour.tsx). */
function Wrap({ staggered, tour, children }: { staggered: boolean; tour?: string; children: ReactNode }) {
  return staggered ? (
    <div className="sm-item-wrap" data-tour={tour}>
      {children}
    </div>
  ) : (
    <>{children}</>
  );
}
