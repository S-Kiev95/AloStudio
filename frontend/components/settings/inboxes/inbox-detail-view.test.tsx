import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { META_PAYMENT_METHODS_URL } from "@/lib/meta-billing";

const { useInbox } = vi.hoisted(() => ({ useInbox: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/inboxes", async (original) => ({
  ...(await original<typeof import("@/lib/api/inboxes")>()),
  useInbox,
}));
// Los paneles que le piden lo suyo al servidor no hacen falta acá.
vi.mock("./inbox-members-panel", () => ({ InboxMembersPanel: () => null }));
vi.mock("./inbox-bot-panel", () => ({ InboxBotPanel: () => null }));
vi.mock("./handoff-assignee-panel", () => ({ HandoffAssigneePanel: () => null }));
vi.mock("@/components/calls/whatsapp-calls-card", () => ({ WhatsappCallsCard: () => null }));

import { InboxDetailView } from "./inbox-detail-view";

function renderInbox(inbox: Record<string, unknown>) {
  useInbox.mockReturnValue({
    data: { id: 7, name: "Ventas", ...inbox },
    isLoading: false,
    isError: false,
  });
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <InboxDetailView accountId="1" inboxId={7} />
    </QueryClientProvider>,
  );
}

const TITLE = "Los mensajes de WhatsApp se los pagás a Meta";

describe("InboxDetailView", () => {
  it("en una bandeja de WhatsApp dice quién paga y dónde se carga el medio de pago", () => {
    renderInbox({ channel_type: "Channel::Whatsapp", provider: "whatsapp_cloud" });
    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Cargar el medio de pago en Meta" }),
    ).toHaveAttribute("href", META_PAYMENT_METHODS_URL);
  });

  it.each([
    // 360dialog cobra por su cuenta, no Meta.
    ["otro proveedor de WhatsApp", { channel_type: "Channel::Whatsapp", provider: "default" }],
    ["Telegram", { channel_type: "Channel::Telegram", provider: null }],
  ])("no lo dice en %s", (_, inbox) => {
    renderInbox(inbox);
    expect(screen.getByRole("heading", { name: "Ventas" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: TITLE })).not.toBeInTheDocument();
  });
});
