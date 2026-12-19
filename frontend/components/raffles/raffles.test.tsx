import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { ConfirmDialogProvider } from "@/components/ui/confirm-dialog";
import { ROLE_ADMINISTRATOR, ROLE_AGENT } from "@/lib/api/account";
import type { RaffleDetail } from "@/lib/api/raffles";

import { RafflesView } from "./raffles-view";

const DAY = 86_400_000;
const winner = {
  id: 7,
  position: 1,
  username: "ana",
  text: "yo quiero",
  commented_at: new Date(Date.now() - DAY).toISOString(),
  discarded_at: null,
  discard_reason: null,
  public_replied_at: null,
  private_replied_at: null,
  private_until: new Date(Date.now() + 6 * DAY).toISOString(),
  can_write_privately: true,
};
const open: RaffleDetail = {
  id: 4,
  title: "Navidad",
  prize: "Un curso",
  terms: "Bases",
  keyword: null,
  winners: 1,
  closes_at: new Date(Date.now() - 3600_000).toISOString(),
  status: "open",
  drawn_at: null,
  seed: null,
  error: null,
  permalink: "https://instagram.com/p/1",
  caption: "Sorteo",
  entries: 0,
  current_winners: [],
  discarded: [],
};
const drawn: RaffleDetail = {
  ...open,
  status: "drawn",
  drawn_at: new Date().toISOString(),
  seed: "abc123",
  entries: 12,
  current_winners: [winner],
};

let raffle: RaffleDetail = open;
let role = ROLE_ADMINISTRATOR;
let body: Record<string, unknown> | null = null;
let failed: string[] = [];
const API = "*/api/v1/accounts/1/raffles";

const server = setupServer(
  http.get("*/api/v1/profile", () =>
    HttpResponse.json({
      data: { id: 1, name: "A", email: "a@a.test", accounts: [{ id: 1, name: "X", role }] },
    }),
  ),
  http.get("*/api/v1/accounts/1/inboxes", () =>
    HttpResponse.json({
      payload: [
        { id: 2, name: "WhatsApp", channel_type: "Channel::Whatsapp" },
        { id: 3, name: "Mi tienda", channel_type: "Channel::Instagram" },
      ],
    }),
  ),
  http.get(`${API}/media`, () =>
    HttpResponse.json({
      payload: [{ id: "179", caption: "Sorteo de fin de año", permalink: null, image_url: null }],
    }),
  ),
  http.get(API, () => HttpResponse.json({ payload: [raffle] })),
  http.post(API, async ({ request }) => {
    body = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json(open);
  }),
  http.get(`${API}/4`, () => HttpResponse.json(raffle)),
  http.post(`${API}/4/draw`, () => {
    raffle = drawn;
    return HttpResponse.json({ ...open, status: "drawing" });
  }),
  http.post(`${API}/4/entries/7/notify`, async ({ request }) => {
    body = (await request.json()) as Record<string, unknown>;
    raffle = {
      ...drawn,
      current_winners: [{ ...winner, public_replied_at: new Date().toISOString() }],
    };
    return HttpResponse.json({ ...raffle, failed });
  }),
  http.post(`${API}/4/entries/7/discard`, async ({ request }) => {
    body = (await request.json()) as Record<string, unknown>;
    raffle = {
      ...drawn,
      current_winners: [{ ...winner, id: 8, position: 2, username: "beto" }],
      discarded: [{ ...winner, discard_reason: "Es menor" }],
    };
    return HttpResponse.json(raffle);
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  raffle = open;
  role = ROLE_ADMINISTRATOR;
  body = null;
  failed = [];
});
afterAll(() => server.close());

function wrap(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ConfirmDialogProvider>{ui}</ConfirmDialogProvider>
    </QueryClientProvider>,
  );
}

async function openRaffle() {
  wrap(<RafflesView accountId="1" />);
  fireEvent.click(await screen.findByRole("button", { name: /Navidad/ }));
}

describe("RafflesView", () => {
  it("creates one on a post of the Instagram account", async () => {
    wrap(<RafflesView accountId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Nuevo sorteo" }));
    const create = screen.getByRole("button", { name: "Crear sorteo" });
    fireEvent.click(await screen.findByRole("button", { name: "Sorteo de fin de año" }));
    fireEvent.change(screen.getByLabelText("Nombre del sorteo"), { target: { value: "Navidad" } });
    fireEvent.change(screen.getByLabelText("Premio"), { target: { value: "Un curso" } });
    expect(create).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Fecha de cierre"), {
      target: { value: "2030-01-02T10:00" },
    });
    // The terms come with Instagram's required release.
    expect(screen.getByLabelText<HTMLTextAreaElement>("Bases y condiciones").value).toContain(
      "Instagram",
    );
    fireEvent.click(create);
    await waitFor(() =>
      expect(body).toMatchObject({
        inbox_id: 3,
        ig_media_id: "179",
        winners: 1,
        closes_at: new Date("2030-01-02T10:00").toISOString(),
      }),
    );
  });

  it("draws after asking, and shows the winner and the proof", async () => {
    await openRaffle();
    fireEvent.click(await screen.findByRole("button", { name: "Sortear" }));
    const dialog = await screen.findByRole("alertdialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Sortear" }));
    expect(await screen.findByRole("heading", { name: "@ana" })).toBeInTheDocument();
    expect(screen.getByText("abc123")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /CSV/ }).getAttribute("href")).toContain(
      "/raffles/4/export?format=csv",
    );
  });

  it("doesn't draw before the close", async () => {
    raffle = { ...open, closes_at: new Date(Date.now() + DAY).toISOString() };
    await openRaffle();
    expect(await screen.findByRole("button", { name: "Sortear" })).toBeDisabled();
  });

  it("tells the winner, and offers only what is missing after a failure", async () => {
    raffle = drawn;
    failed = ["private"];
    await openRaffle();
    fireEvent.click(await screen.findByRole("button", { name: "Avisar" }));
    fireEvent.click(screen.getByRole("button", { name: "Mandar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no aceptó el mensaje privado");
    expect(body?.public_message).toContain("@ana");
    expect(body?.private_message).toContain("Navidad");
    await waitFor(() =>
      expect(screen.queryByLabelText("Respuesta pública al comentario")).toBeNull(),
    );
    expect(screen.getByLabelText("Mensaje privado")).toBeInTheDocument();
  });

  it("discards with a reason and goes to the next", async () => {
    raffle = drawn;
    await openRaffle();
    fireEvent.click(await screen.findByRole("button", { name: "Descartar" }));
    const go = screen.getByRole("button", { name: "Descartar y pasar al siguiente" });
    expect(go).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Motivo"), { target: { value: "Es menor" } });
    fireEvent.click(go);
    expect(await screen.findByRole("heading", { name: "@beto" })).toBeInTheDocument();
    expect(screen.getByText(/@ana: Es menor/)).toBeInTheDocument();
  });

  it("is for administrators only", async () => {
    role = ROLE_AGENT;
    wrap(<RafflesView accountId="1" />);
    expect(await screen.findByText("Solo los administradores ven los sorteos.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nuevo sorteo" })).toBeNull();
  });
});
