import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DashboardShell } from "./dashboard-shell";

vi.mock("next/navigation", () => ({
  usePathname: () => "/accounts/1/conversations",
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));

vi.mock("next-themes", () => ({
  useTheme: () => ({ theme: "dark", setTheme: vi.fn() }),
}));

vi.mock("@/lib/api/inboxes", () => ({
  useHasWhatsappInbox: () => false,
}));

// The «?» opens the Agent: hidden while the account has no mode.
vi.mock("@/lib/api/agent", () => ({
  useAgentStatus: () => ({ data: null }),
}));

vi.mock("@/lib/api/notifications", () => ({
  NOTIFICATION_TYPE_LABELS: {},
  notificationHref: () => null,
  useUnreadCount: () => ({ data: 0 }),
  useNotifications: () => ({ data: { payload: [] }, isLoading: false }),
  useMarkNotificationRead: () => ({ mutate: vi.fn() }),
  useMarkAllNotificationsRead: () => ({ mutate: vi.fn(), isPending: false }),
  useDeleteNotification: () => ({ mutate: vi.fn() }),
}));

vi.mock("@/lib/realtime/use-cable", () => ({
  useCable: () => {},
}));

const PROFILE = {
  id: 1,
  name: "Sofía Costa",
  email: "sofia@ctc.edu.uy",
  availableName: "Sofía Costa",
  avatarUrl: null,
  pubsubToken: null,
  activeAccountId: 1,
  locale: "es",
  tourPending: false,
  accounts: [{ id: 1, name: "Instituto CTC", role: "administrator" }],
};

describe("DashboardShell — el botón de la persona", () => {
  it("muestra su foto, o sus iniciales si no tiene", () => {
    const shell = (avatarUrl: string | null) => (
      <QueryClientProvider client={new QueryClient()}>
        <DashboardShell accountId="1" profile={{ ...PROFILE, avatarUrl }}>
          <div>Contenido</div>
        </DashboardShell>
      </QueryClientProvider>
    );
    const { rerender } = render(shell(null));
    const button = () => screen.getByLabelText("Menú de usuario");
    expect(button()).toHaveTextContent("SC");
    expect(button().querySelector("img")).toBeNull();

    rerender(shell("/api/backend/api/v1/users/1/avatar?v=abc"));
    expect(button().querySelector("img")).toHaveAttribute(
      "src",
      "/api/backend/api/v1/users/1/avatar?v=abc",
    );
  });
});

describe("DashboardShell — barra superior móvil y cajón", () => {
  it("mantiene el cartel neón sin recorte max-lg:truncate y cierra el cajón con Escape", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <DashboardShell accountId="1" profile={PROFILE}>
          <div>Contenido</div>
        </DashboardShell>
      </QueryClientProvider>,
    );

    const heading = screen.getByRole("heading", { level: 1, name: "Bandeja" });
    expect(heading.className).not.toContain("max-lg:truncate");

    // Open the menu and verify Escape closes it.
    const toggle = screen.getByRole("button", { name: "Abrir menú" });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getAllByRole("button", { name: "Cerrar menú" }).length,
    ).toBeGreaterThan(0);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveAccessibleName("Abrir menú");
  });
});
