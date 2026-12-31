import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CrmTabs } from "@/components/crm/crm-tabs";
import type { Profile } from "@/lib/auth/profile";

import { DashboardShell } from "./dashboard-shell";
import { createTranslate } from "@/lib/i18n/translate";

import { activeNavItemKey, NAV_ITEMS } from "./nav";
import { SidebarNav } from "./sidebar-nav";

let mockPathname = "/accounts/1/publications";

vi.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}));

vi.mock("@/lib/realtime/use-cable", () => ({
  useCable: () => {},
}));

vi.mock("@/lib/api/inboxes", () => ({
  useHasWhatsappInbox: () => true,
}));

vi.mock("./help-button", () => ({
  HelpButton: () => null,
}));
vi.mock("./notification-bell", () => ({
  NotificationBell: () => <div data-testid="notification-bell" />,
}));

vi.mock("@/components/billing/subscription-gate", () => ({
  SubscriptionGate: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/components/calls/call-dock", () => ({
  CallDock: () => <div data-testid="call-dock" />,
}));

const MOCK_PROFILE: Profile = {
  id: 1,
  name: "Ada Lovelace",
  availableName: "Ada Lovelace",
  avatarUrl: null,
  email: "ada@example.com",
  pubsubToken: "tok",
  activeAccountId: 1,
  accounts: [{ id: 1, name: "AloStudio Demo", role: "administrator" }],
  locale: null,
  tourPending: false,
};

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("Every section lights its menu item", () => {
  it.each([
    ["complaints/3", "crm"],
    ["quotes", "crm"],
    ["collections", "crm"],
    ["polls", "campaigns"],
    ["forms", "campaigns"],
    ["raffles", "campaigns"],
    ["flows/3", "flows"],
  ])("%s", (path, key) => {
    expect(activeNavItemKey(`/accounts/1/${path}`, "1")).toBe(key);
  });
});

describe("Navigation and CRM tabs", () => {
  it("lists main sidebar items in the expected order with Agente right after Calendario", () => {
    const t = createTranslate("es");
    expect(NAV_ITEMS.map((i) => t(i.label))).toEqual([
      "Inicio",
      "Calendario",
      "Agente",
      "Estadísticas",
      "Medios",
      "Bandeja",
      "CRM",
      "Instagram",
      "WhatsApp",
      "Flujos",
      "Centro de ayuda",
      "Campañas",
      "Reportes",
      "Gastos",
      "Ajustes",
    ]);
  });

  it("muestra Gastos (con ícono de moneda) y Flujos solo a administradores, y activa /costs", () => {
    expect(activeNavItemKey("/accounts/1/costs", "1")).toBe("costs");

    mockPathname = "/accounts/1/costs";
    const { unmount } = render(
      <DashboardShell accountId="1" profile={{ ...MOCK_PROFILE, accounts: [{ id: 1, name: "Demo", role: 1 }] }}>
        <div>Gastos</div>
      </DashboardShell>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Abrir menú" }));
    const costsLink = screen.getByRole("link", { name: "Gastos" });
    expect(costsLink).toHaveAttribute("href", "/accounts/1/costs");
    expect(costsLink).toHaveAttribute("aria-current", "page");
    expect(costsLink.querySelector("svg[data-icon-name='coin']")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Flujos" })).toHaveAttribute("href", "/accounts/1/flows");
    unmount();

    render(
      <DashboardShell accountId="1" profile={{ ...MOCK_PROFILE, accounts: [{ id: 1, name: "Demo", role: 0 }] }}>
        <div>Operador</div>
      </DashboardShell>,
    );
    expect(screen.queryByRole("link", { name: "Gastos" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Flujos" })).toBeNull();
  });

  it("renders Agente link and activates it on /agent and /agent/[threadId]", () => {
    expect(activeNavItemKey("/accounts/1/agent", "1")).toBe("agent");
    expect(activeNavItemKey("/accounts/1/agent/7", "1")).toBe("agent");

    mockPathname = "/accounts/1/agent/7";
    render(<SidebarNav accountId="1" />);
    const agentLink = screen.getByRole("link", { name: "Agente" });
    expect(agentLink).toHaveAttribute("href", "/accounts/1/agent");
    expect(agentLink).toHaveAttribute("aria-current", "page");
  });

  it("shows WhatsApp only when the account has a WhatsApp inbox", () => {
    mockPathname = "/accounts/1";
    const { unmount } = render(<SidebarNav accountId="1" hiddenKeys={["whatsapp"]} />);
    expect(screen.queryByRole("link", { name: "WhatsApp" })).toBeNull();
    unmount();
    render(<SidebarNav accountId="1" />);
    expect(screen.getByRole("link", { name: "WhatsApp" })).toHaveAttribute(
      "href",
      "/accounts/1/whatsapp",
    );
  });

  it("activates Medios and Estadísticas without marking Calendario", () => {
    expect(activeNavItemKey("/accounts/1/publications", "1")).toBe("calendar");
    expect(activeNavItemKey("/accounts/1/publications/media", "1")).toBe("media");
    expect(activeNavItemKey("/accounts/1/publications/analytics", "1")).toBe(
      "analytics",
    );

    mockPathname = "/accounts/1/publications/media";
    render(<SidebarNav accountId="1" />);
    expect(screen.getByRole("link", { name: "Medios" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(
      screen.getByRole("link", { name: "Calendario" }),
    ).not.toHaveAttribute("aria-current");
  });

  it("activates CRM across Contactos, Productos and Agenda routes and renders CrmTabs", () => {
    expect(activeNavItemKey("/accounts/1/contacts", "1")).toBe("crm");
    expect(activeNavItemKey("/accounts/1/contacts/new", "1")).toBe("crm");
    expect(activeNavItemKey("/accounts/1/products", "1")).toBe("crm");
    expect(activeNavItemKey("/accounts/1/agenda", "1")).toBe("crm");

    mockPathname = "/accounts/1/agenda";
    render(<CrmTabs accountId="1" />);
    expect(screen.getByRole("link", { name: "Contactos" })).not.toHaveAttribute(
      "aria-current",
    );
    expect(screen.getByRole("link", { name: "Productos" })).not.toHaveAttribute(
      "aria-current",
    );
    expect(screen.getByRole("link", { name: "Agenda" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("abre el menú escalonado con todas las opciones e íconos y lo cierra con Escape o al elegir una", () => {
    mockPathname = "/accounts/1/conversations";
    render(
      <DashboardShell accountId="1" profile={MOCK_PROFILE}>
        <div>Contenido</div>
      </DashboardShell>,
    );

    const toggle = screen.getByRole("button", { name: "Abrir menú" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle.querySelector("img")).not.toBeNull(); // the round AloStudio icon
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    const nav = screen.getByRole("navigation", { name: "Principal" });
    for (const item of NAV_ITEMS) {
      const label = createTranslate("es")(item.label);
      const link = within(nav).getByRole("link", { name: label });
      expect(link).toHaveAttribute("data-sm-item");
      expect(link.querySelector("svg")).not.toBeNull();
    }
    expect(within(nav).getByRole("link", { name: "Bandeja" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "AloStudio" })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(toggle);
    fireEvent.click(within(nav).getByRole("link", { name: "CRM" }));
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("mantiene quieto el ícono del ítem activo y anima solo en hover los inactivos del menú", () => {
    mockPathname = "/accounts/1/conversations";
    render(<SidebarNav accountId="1" />);

    const activeLink = screen.getByRole("link", { name: "Bandeja" });
    expect(activeLink).toHaveAttribute("aria-current", "page");
    const activeSvg = activeLink.querySelector("svg[data-icon-animate]");
    expect(activeSvg).toHaveAttribute("data-icon-animate", "none");
    expect(activeSvg).toHaveClass("app-icon-none");

    for (const label of ["Inicio", "Calendario", "Agente", "CRM", "Reportes"]) {
      const link = screen.getByRole("link", { name: label });
      expect(link).toHaveClass("group");
      const svg = link.querySelector("svg[data-icon-animate]");
      expect(svg).toHaveAttribute("data-icon-animate", "hover");
      expect(svg).toHaveClass("app-icon-hover");
    }

    // Ningún ícono del menú lateral corre en bucle constante.
    const nav = screen.getByRole("navigation", { name: "Principal" });
    expect(nav.querySelectorAll("[data-icon-animate='loop']")).toHaveLength(0);
  });
});
