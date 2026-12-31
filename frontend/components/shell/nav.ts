import { createElement } from "react";
import { Settings } from "lucide-react";

import type { MessageKey } from "@/lib/i18n/translate";

import {
  type AppIconComponent,
  AgentIcon,
  BarsIcon,
  BookIcon,
  CalendarIcon,
  CoinIcon,
  FlowIcon,
  HomeIcon,
  InboxIcon,
  InstagramNavIcon,
  MediaIcon,
  MegaphoneIcon,
  PeopleIcon,
  StatsIcon,
  WhatsappNavIcon,
} from "./app-icons";
import type { GlassColor } from "@/components/ui/glass-icon";

const SettingsNavIcon: AppIconComponent = ({
  className,
  "aria-hidden": ariaHidden,
}) => createElement(Settings, { className, "aria-hidden": ariaHidden });

export type NavItem = {
  key: string;
  /** Message key of the label, e.g. `"nav.home"`; render with `t()`. */
  label: MessageKey;
  icon: AppIconComponent;
  segment: string; // "" = account home
  /** Additional segments under `/accounts/[accountId]/` that activate this item. */
  matchSegments?: string[];
  /** Color of the card behind the icon's glass tile. */
  color: GlassColor;
};

export const NAV_ITEMS: NavItem[] = [
  { key: "home", color: "blue", label: "nav.home", icon: HomeIcon, segment: "" },
  {
    key: "calendar", color: "orange",
    label: "nav.calendar",
    icon: CalendarIcon,
    segment: "publications",
  },
  {
    key: "agent", color: "purple",
    label: "nav.agent",
    icon: AgentIcon,
    segment: "agent",
  },
  {
    key: "analytics", color: "teal",
    label: "nav.analytics",
    icon: StatsIcon,
    segment: "publications/analytics",
  },
  {
    key: "media", color: "pink",
    label: "nav.media",
    icon: MediaIcon,
    segment: "publications/media",
  },
  {
    key: "conversations", color: "indigo",
    label: "nav.conversations",
    icon: InboxIcon,
    segment: "conversations",
  },
  {
    key: "crm", color: "green",
    label: "nav.crm",
    icon: PeopleIcon,
    segment: "contacts",
    matchSegments: [
      "contacts",
      "companies",
      "opportunities",
      "quotes",
      "collections",
      "tasks",
      "complaints",
      "products",
      "agenda",
    ],
  },
  { key: "instagram", color: "pink", label: "nav.instagram", icon: InstagramNavIcon, segment: "instagram" },
  { key: "whatsapp", color: "green", label: "nav.whatsapp", icon: WhatsappNavIcon, segment: "whatsapp" },
  { key: "flows", color: "purple", label: "nav.flows", icon: FlowIcon, segment: "flows" },
  {
    key: "help-center", color: "teal",
    label: "nav.helpCenter",
    icon: BookIcon,
    segment: "help-center",
  },
  {
    key: "campaigns", color: "red",
    label: "nav.campaigns",
    icon: MegaphoneIcon,
    segment: "campaigns",
    matchSegments: ["campaigns", "polls", "forms", "raffles"],
  },
  { key: "reports", color: "indigo", label: "nav.reports", icon: BarsIcon, segment: "reports" },
  { key: "costs", color: "orange", label: "nav.costs", icon: CoinIcon, segment: "costs" },
  { key: "settings", color: "graphite", label: "nav.settings", icon: SettingsNavIcon, segment: "settings" },
];

/** Flat main section list up top with Ajustes pinned to the bottom (DESIGN.md). */
export type NavGroup = { label: string | null; keys: string[] };

export const NAV_GROUPS: NavGroup[] = [
  {
    label: null,
    keys: [
      "home",
      "calendar",
      "agent",
      "analytics",
      "media",
      "conversations",
      "crm",
      "instagram",
      "whatsapp",
      "flows",
      "help-center",
      "campaigns",
      "reports",
      "costs",
    ],
  },
  { label: null, keys: ["settings"] },
];

export function navHref(accountId: string, segment: string): string {
  return segment ? `/accounts/${accountId}/${segment}` : `/accounts/${accountId}`;
}

/**
 * Resolve which ``NavItem.key`` is active for ``pathname`` using longest-prefix
 * matching so ``publications/media`` and ``publications/analytics`` do not
 * highlight ``Calendario`` (``publications``), while subroutes and CRM tabs do.
 */
export function activeNavItemKey(
  pathname: string,
  accountId: string,
): string | null {
  const homeHref = navHref(accountId, "");
  if (pathname === homeHref) return "home";

  let bestKey: string | null = null;
  let bestLen = -1;

  for (const item of NAV_ITEMS) {
    const segments = item.matchSegments ?? (item.segment ? [item.segment] : []);
    for (const seg of segments) {
      if (!seg) continue;
      const href = navHref(accountId, seg);
      if (pathname === href || pathname.startsWith(`${href}/`)) {
        if (href.length > bestLen) {
          bestLen = href.length;
          bestKey = item.key;
        }
      }
    }
  }

  return bestKey;
}
