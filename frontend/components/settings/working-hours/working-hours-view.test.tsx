import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { WorkingHoursView } from "./working-hours-view";

const hours = Array.from({ length: 7 }, (_, day) => ({
  id: day + 1,
  inbox_id: 3,
  account_id: 1,
  day_of_week: day,
  closed_all_day: day === 0 || day === 6,
  open_all_day: false,
  open_hour: day === 0 || day === 6 ? null : 9,
  open_minutes: day === 0 || day === 6 ? null : 0,
  close_hour: day === 0 || day === 6 ? null : 17,
  close_minutes: day === 0 || day === 6 ? null : 0,
}));

let inboxPatch: Record<string, unknown> | null = null;
let hoursSaved = false;

const server = setupServer(
  http.get("*/inboxes", () =>
    HttpResponse.json({
      payload: [{ id: 3, channel_id: 1, name: "WhatsApp CTC", channel_type: "Channel::Whatsapp" }],
    }),
  ),
  http.get("*/inboxes/3", () =>
    HttpResponse.json({
      id: 3,
      channel_id: 1,
      name: "WhatsApp CTC",
      channel_type: "Channel::Whatsapp",
      working_hours_enabled: false,
      timezone: "UTC",
    }),
  ),
  http.get("*/inboxes/3/working_hours", () => HttpResponse.json(hours)),
  http.patch("*/inboxes/3", async ({ request }) => {
    inboxPatch = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ id: 3, ...inboxPatch });
  }),
  http.patch("*/inboxes/3/working_hours", () => {
    hoursSaved = true;
    return HttpResponse.json(hours);
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  inboxPatch = null;
  hoursSaved = false;
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <WorkingHoursView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("WorkingHoursView", () => {
  it("turns the inbox's hours on in its time zone", async () => {
    renderView();
    const use = await screen.findByRole("checkbox", { name: /Usar este horario en la bandeja/ });
    await waitFor(() => expect(use).toBeEnabled());
    expect(use).not.toBeChecked();
    expect(screen.getByLabelText("Zona horaria")).toHaveValue("UTC");

    fireEvent.click(use);
    fireEvent.change(screen.getByLabelText("Zona horaria"), {
      target: { value: "America/Montevideo" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Cambios guardados.")).toBeInTheDocument();
    expect(inboxPatch).toEqual({ working_hours_enabled: true, timezone: "America/Montevideo" });
    expect(hoursSaved).toBe(true);
  });

  it("saves only the days when the switch and the zone stay as they were", async () => {
    renderView();
    const use = await screen.findByRole("checkbox", { name: /Usar este horario en la bandeja/ });
    await waitFor(() => expect(use).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Cambios guardados.")).toBeInTheDocument();
    expect(inboxPatch).toBeNull();
    expect(hoursSaved).toBe(true);
  });
});
