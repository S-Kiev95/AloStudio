import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import type { LiveDetail } from "@/lib/api/lives";

import { LiveDetailView } from "./live-detail-view";
import { LivesView } from "./lives-view";

const push = vi.fn();
let admin = true;

vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api/profile", () => ({ useIsAccountAdmin: () => admin }));

const BASE = "*/api/v1/accounts/1";
const LIVE: LiveDetail = {
  id: 9,
  channel_id: 3,
  title: "Charla abierta",
  description: null,
  scheduled_for: "2026-12-28T18:00:00+00:00",
  privacy_status: "unlisted",
  made_for_kids: false,
  auto_stop: true,
  state: "live",
  receiving: true,
  started_at: "2026-12-28T18:01:00+00:00",
  ended_at: null,
  permalink: "https://www.youtube.com/watch?v=LB1",
  problem: null,
  chat: {
    open: true,
    messages: [
      {
        id: "M1",
        author: "Ana",
        author_avatar: null,
        from_channel: false,
        text: "¿Hay becas?",
        published_at: null,
      },
    ],
  },
};
const CHANNEL = {
  id: 3,
  network: "youtube",
  name: "Canal CTC",
  username: null,
  avatar_url: null,
  inbox_id: null,
  status: "active",
  status_message: null,
};

let detail: LiveDetail = LIVE;
let created: Record<string, unknown> | null = null;
let keyReads = 0;
let sent: unknown = null;

const server = setupServer(
  http.get(`${BASE}/lives`, () => HttpResponse.json([])),
  http.get(`${BASE}/lives/9`, () => HttpResponse.json(detail)),
  http.get(`${BASE}/lives/9/stream_key`, () => {
    keyReads += 1;
    return HttpResponse.json({ address: "rtmps://a.example.com/live2", key: "clave-1234" });
  }),
  http.post(`${BASE}/lives`, async ({ request }) => {
    created = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ ...LIVE, state: "scheduled", warning: null });
  }),
  http.post(`${BASE}/lives/9/chat`, async ({ request }) => {
    sent = await request.json();
    return HttpResponse.json(detail.chat);
  }),
  http.get(`${BASE}/publications/channels`, () => HttpResponse.json([CHANNEL])),
  http.get(`${BASE}/media_assets`, () => HttpResponse.json([])),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  admin = true;
  detail = LIVE;
  created = null;
  keyReads = 0;
  sent = null;
});
afterEach(() => {
  cleanup();
  server.resetHandlers();
  vi.clearAllMocks();
});
afterAll(() => server.close());

function show(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

describe("Vivos", () => {
  it("programa un vivo y abre su pantalla", async () => {
    show(<LivesView accountId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Programar un vivo" }));
    const submit = screen.getByRole("button", { name: "Programar" });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/^Título/), { target: { value: "Charla" } });
    fireEvent.change(screen.getByLabelText(/^Fecha y hora/), {
      target: { value: "2030-01-10T18:00" },
    });
    fireEvent.click(submit);
    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/1/publications/lives/9"));
    expect(created).toMatchObject({
      channel_id: 3,
      title: "Charla",
      privacy_status: "private",
      auto_stop: true,
      made_for_kids: false,
    });
    expect(created?.scheduled_for).toBe(new Date("2030-01-10T18:00").toISOString());
  });

  it("solo pide la clave cuando la piden, y la muestra tapada", async () => {
    show(<LiveDetailView accountId="1" liveId={9} />);
    const button = await screen.findByRole("button", { name: "Mostrar los datos para OBS" });
    expect(keyReads).toBe(0);
    fireEvent.click(button);
    const key = await screen.findByLabelText("Clave de transmisión");
    expect(key).toHaveAttribute("type", "password");
    fireEvent.click(screen.getByRole("button", { name: "Mostrar la clave" }));
    expect(key).toHaveAttribute("type", "text");
    expect(keyReads).toBe(1);
  });

  it("muestra el chat y escribe como el canal", async () => {
    show(<LiveDetailView accountId="1" liveId={9} />);
    expect(await screen.findByText(/¿Hay becas\?/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Escribí en el chat como el canal…"), {
      target: { value: "Sí" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
    await waitFor(() => expect(sent).toEqual({ text: "Sí" }));
  });

  it("a quien no administra no le ofrece la clave, el chat ni terminar", async () => {
    admin = false;
    show(<LiveDetailView accountId="1" liveId={9} />);
    expect(await screen.findByText(/¿Hay becas\?/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("al terminar queda la grabación, sin los datos para OBS", async () => {
    detail = { ...LIVE, state: "ended", receiving: false, chat: { ...LIVE.chat, open: false } };
    show(<LiveDetailView accountId="1" liveId={9} />);
    expect(await screen.findByRole("link", { name: /Ver la grabación/ })).toHaveAttribute(
      "href",
      LIVE.permalink,
    );
    expect(screen.queryByText("Transmitir con OBS")).toBeNull();
  });
});
