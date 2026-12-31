import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { placeCard } from "./app-tour";
import { DashboardShell } from "./dashboard-shell";

let pathname = "/accounts/1";
let inboxes: { id: number }[] = [];
let gateOpen = true;
const apiFetch = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => pathname,
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));
vi.mock("next-themes", () => ({ useTheme: () => ({ theme: "dark", setTheme: vi.fn() }) }));
vi.mock("@/lib/api/fetcher", async (original) => ({
  ...(await original<object>()),
  apiFetch: (...args: unknown[]) => apiFetch(...args),
}));
vi.mock("@/lib/api/inboxes", () => ({
  useHasWhatsappInbox: () => false,
  useInboxes: () => ({ data: inboxes }),
}));
vi.mock("@/lib/api/agent", () => ({ useAgentStatus: () => ({ data: { enabled: true } }) }));
vi.mock("@/lib/realtime/use-cable", () => ({ useCable: () => {} }));
vi.mock("./notification-bell", () => ({ NotificationBell: () => null }));
vi.mock("./live-toasts", () => ({ LiveToasts: () => null }));
vi.mock("@/components/billing/subscription-gate", () => ({
  SubscriptionGate: ({ children }: { children: React.ReactNode }) => (gateOpen ? children : "Elegí un plan"),
}));

const profile = (over: { tourPending?: boolean; role?: string; name?: string } = {}) => ({
  id: 1,
  name: over.name ?? "Sofía Costa",
  email: "sofia@example.com",
  availableName: null,
  avatarUrl: null,
  pubsubToken: null,
  activeAccountId: 1,
  locale: "es",
  tourPending: over.tourPending ?? true,
  accounts: [{ id: 1, name: "Instituto", role: over.role ?? "administrator" }],
});

function show(person = profile()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <DashboardShell accountId="1" profile={person}>
        <p>Contenido</p>
      </DashboardShell>
    </QueryClientProvider>,
  );
}

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const WELCOME = "Sofía, te damos la bienvenida a AloStudio";
const menuIsOpen = () => document.querySelector(".sm-root")?.hasAttribute("data-open");

beforeEach(() => {
  pathname = "/accounts/1";
  inboxes = [];
  gateOpen = true;
  apiFetch.mockReset();
  apiFetch.mockResolvedValue({ data: { ui_settings: { locale: "es", tour: "pending" } } });
});

describe("the tour of the app", () => {
  it("welcomes someone new, once", async () => {
    show();
    expect(screen.getByRole("heading", { name: WELCOME })).toBeInTheDocument();

    press("Ahora no");
    expect(screen.queryByRole("heading", { name: WELCOME })).toBeNull();
    await waitFor(() => expect(apiFetch).toHaveBeenCalledTimes(2));
    // The language saved there stays.
    expect(JSON.parse(apiFetch.mock.calls[1]![1].body)).toEqual({
      profile: { ui_settings: { locale: "es", tour: "done" } },
    });
  });

  it("goes through the menu and ends on connecting a channel", () => {
    show();
    press("Mostrame");
    expect(screen.getByText("1 de 7")).toBeInTheDocument();
    expect(menuIsOpen()).toBe(false);

    const seen: string[] = [];
    for (let i = 0; i < 5; i += 1) {
      press("Siguiente");
      expect(menuIsOpen()).toBe(true);
      seen.push(document.querySelector(".app-tour h2")!.textContent!);
    }
    expect(seen).toEqual(["Calendario", "Agente", "Bandeja", "CRM", "Ajustes"]);

    press("Siguiente");
    expect(screen.getByRole("heading", { name: "Ayuda" })).toBeInTheDocument();
    expect(menuIsOpen()).toBe(false);
    press("Atrás");
    expect(screen.getByText("6 de 7")).toBeInTheDocument();
    press("Siguiente");
    press("Siguiente");

    const connect = screen.getByRole("link", { name: "Conectar un canal" });
    expect(connect).toHaveAttribute("href", "/accounts/1/settings/inboxes/new");
  });

  it("sends whoever can't connect a channel, or has one, to the inbox", () => {
    const end = () => {
      press("Mostrame");
      for (let i = 0; i < 7; i += 1) press("Siguiente");
      // The home behind has links of its own.
      return document.querySelector(".app-tour a")?.getAttribute("href");
    };
    const { unmount } = show(profile({ role: "agent" }));
    expect(end()).toBe("/accounts/1/conversations");
    unmount();
    inboxes = [{ id: 5 }];
    show();
    expect(end()).toBe("/accounts/1/conversations");
  });

  it("waits for the home, and for a plan", () => {
    pathname = "/accounts/1/conversations";
    const { unmount } = show();
    expect(document.querySelector(".app-tour")).toBeNull();
    unmount();
    pathname = "/accounts/1";
    gateOpen = false;
    show();
    expect(document.querySelector(".app-tour")).toBeNull();
  });

  it("is in the user menu for everybody else", async () => {
    show(profile({ tourPending: false }));
    expect(document.querySelector(".app-tour")).toBeNull();
    fireEvent.click(screen.getByText("Ver el recorrido"));
    expect(screen.getByRole("heading", { name: WELCOME })).toBeInTheDocument();
    press("Ahora no");
    await act(async () => {});
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("doesn't greet by an email", () => {
    show(profile({ name: "sofia@example.com" }));
    expect(screen.getByRole("heading", { name: "Te damos la bienvenida a AloStudio" })).toBeInTheDocument();
  });
});

describe("placeCard", () => {
  const card = { w: 320, h: 180 };
  const wide = { w: 1280, h: 800 };
  const phone = { w: 360, h: 640 };

  it("sits beside a menu row, under a button, in the middle without either", () => {
    expect(placeCard({ x: 4, y: 300, w: 330, h: 56 }, card, wide, true)).toEqual({ x: 348, y: 238 });
    expect(placeCard({ x: 20, y: 20, w: 80, h: 52 }, card, wide)).toEqual({ x: 12, y: 86 });
    expect(placeCard(null, card, wide)).toEqual({ x: 480, y: 310 });
  });

  it("goes under or over the row on a phone, and stays on the screen", () => {
    expect(placeCard({ x: 4, y: 300, w: 352, h: 56 }, card, phone, true)).toEqual({ x: 20, y: 370 });
    expect(placeCard({ x: 4, y: 560, w: 352, h: 56 }, card, phone, true)).toEqual({ x: 20, y: 366 });
    expect(placeCard({ x: 1200, y: 20, w: 48, h: 48 }, card, wide)).toEqual({ x: 948, y: 82 });
  });
});
