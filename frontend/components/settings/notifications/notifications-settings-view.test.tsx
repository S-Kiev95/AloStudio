import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { NotificationsSettingsView } from "./notifications-settings-view";

const SETTINGS = "*/api/v1/accounts/1/notification_settings";

let settings = {};
let saved: Record<string, unknown> | null = null;

const server = setupServer(
  http.get("*/api/v1/notification_subscriptions/vapid_key", () =>
    HttpResponse.json({ public_key: "", enabled: false }),
  ),
  http.get(SETTINGS, () => HttpResponse.json(settings)),
  http.patch(SETTINGS, async ({ request }) => {
    saved = (await request.json()) as Record<string, unknown>;
    settings = { ...settings, ...saved };
    return HttpResponse.json(settings);
  }),
  http.post(`${SETTINGS}/telegram`, () =>
    HttpResponse.json({ url: "https://t.me/avisos_bot?start=abc" }),
  ),
  http.delete(`${SETTINGS}/telegram`, () => {
    settings = { ...settings, telegram_connected: false };
    return HttpResponse.json(settings);
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function show(telegram: { telegram_available: boolean; telegram_connected: boolean }) {
  saved = null;
  settings = {
    id: 1,
    account_id: 1,
    user_id: 7,
    selected_email_flags: [],
    selected_push_flags: ["participating_conversation_new_message"],
    selected_whatsapp_flags: [],
    whatsapp_number: null,
    selected_telegram_flags: [],
    ...telegram,
  };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <NotificationsSettingsView accountId="1" />
    </QueryClientProvider>,
  );
}

const BY_EMAIL = "Email — Mensaje nuevo donde participás";
const BY_TELEGRAM = "Telegram — Mensaje nuevo donde participás";

describe("NotificationsSettingsView", () => {
  it("no ofrece Telegram si la instalación no tiene el bot", async () => {
    show({ telegram_available: false, telegram_connected: false });
    await screen.findByRole("columnheader", { name: "En la app" });
    expect(screen.queryByText("Telegram")).not.toBeInTheDocument();
  });

  it("conecta Telegram con el enlace y no pierde lo que estaba sin guardar", async () => {
    show({ telegram_available: true, telegram_connected: false });
    fireEvent.click(await screen.findByRole("checkbox", { name: BY_EMAIL }));

    fireEvent.click(screen.getByRole("button", { name: "Conectar Telegram" }));
    const link = await screen.findByRole("link", { name: "Abrir Telegram" });
    expect(link).toHaveAttribute("href", "https://t.me/avisos_bot?start=abc");
    expect(link).toHaveFocus();
    expect(screen.queryByRole("checkbox", { name: BY_TELEGRAM })).not.toBeInTheDocument();

    // They pressed «Iniciar» in Telegram: it shows here on its own.
    settings = {
      ...settings,
      telegram_connected: true,
      selected_telegram_flags: ["participating_conversation_new_message"],
    };
    expect(
      await screen.findByRole("checkbox", { name: BY_TELEGRAM }, { timeout: 5_000 }),
    ).toBeChecked();
    expect(screen.getByRole("checkbox", { name: BY_EMAIL })).toBeChecked();

    fireEvent.click(screen.getByRole("checkbox", { name: BY_TELEGRAM }));
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() =>
      expect(saved).toEqual({
        selected_email_flags: ["participating_conversation_new_message"],
        selected_push_flags: ["participating_conversation_new_message"],
        selected_telegram_flags: [],
      }),
    );

    // Undone, the used link isn't offered again.
    fireEvent.click(screen.getByRole("button", { name: "Desconectar" }));
    await screen.findByRole("button", { name: "Conectar Telegram" });
    expect(screen.queryByRole("checkbox", { name: BY_TELEGRAM })).not.toBeInTheDocument();
  }, 10_000);
});
