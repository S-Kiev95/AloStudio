import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import type { Channel, Publication } from "@/lib/api/publications";

import { PublicationDetailDialog } from "./publication-detail-dialog";

const IG_CHANNEL: Channel = {
  id: 10,
  network: "instagram",
  name: "AloStudio IG",
  username: "alostudio",
  avatar_url: null,
  status: "active",
  status_message: null,
  inbox_id: 3,
};

const THREADS_CHANNEL: Channel = {
  id: 20,
  network: "threads",
  name: "AloStudio Threads",
  username: "alostudio_th",
  avatar_url: null,
  status: "active",
  status_message: null,
  inbox_id: null,
};

const PARTIAL_PUB: Publication = {
  id: 501,
  account_id: 1,
  content: "Colección cápsula disponible en web",
  media: [{ type: "image", url: "https://s3.example/capsula.jpg", media_id: 7 }],
  scheduled_for: "2026-10-28T15:00:00Z",
  state: "partially_published",
  created_by_id: 1,
  published_at: "2026-10-28T15:00:10Z",
  created_at: "2026-10-27T10:00:00Z",
  updated_at: "2026-10-28T15:01:00Z",
  targets: [
    {
      id: 9001,
      channel: IG_CHANNEL,
      settings: { post_type: "feed" },
      content_override: null,
      state: "published",
      external_id: "1790001",
      permalink: "https://instagram.com/p/capsula",
      error_code: null,
      error_message: null,
      attempts: 1,
      published_at: "2026-10-28T15:00:10Z",
      metrics: {
        views: 1840,
        reach: 1210,
        likes: 96,
      },
      metrics_updated_at: new Date(Date.now() - 15 * 60_000).toISOString(),
      metrics_error: null,
      supports_delete: true,
    },
    {
      id: 9002,
      channel: THREADS_CHANNEL,
      settings: {},
      content_override: null,
      state: "failed",
      external_id: null,
      permalink: null,
      error_code: "token_expired",
      error_message: "El token de Threads venció; reconectá la cuenta.",
      attempts: 2,
      published_at: null,
      metrics: {},
      metrics_updated_at: null,
      metrics_error: null,
    },
  ],
};

const FAILED_PUB: Publication = {
  ...PARTIAL_PUB,
  id: 502,
  state: "failed",
  targets: [PARTIAL_PUB.targets[1]],
};

const server = setupServer(
  http.get("*/api/v1/accounts/1/publications/501", () =>
    HttpResponse.json(PARTIAL_PUB),
  ),
  http.get("*/api/v1/accounts/1/publications/502", () =>
    HttpResponse.json(FAILED_PUB),
  ),
);

beforeAll(() => {
  server.listen({ onUnhandledRequest: "bypass" });
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});

afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
});
afterAll(() => server.close());

function renderDetail({
  publication = PARTIAL_PUB,
  isAdmin,
  onClose = vi.fn(),
}: {
  publication?: Publication;
  isAdmin: boolean;
  onClose?: () => void;
}) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <PublicationDetailDialog
        accountId="1"
        publication={publication}
        open={true}
        onClose={onClose}
        isAdmin={isAdmin}
      />
    </QueryClientProvider>,
  );
}

describe("PublicationDetailDialog", () => {
  it("muestra cifras, 'actualizado hace…', error del destino y link, y oculta acciones a un agente", async () => {
    renderDetail({ isAdmin: false });

    expect(
      await screen.findByText("Colección cápsula disponible en web"),
    ).toBeInTheDocument();

    // Permalink
    const link = screen.getByRole("link", { name: /Ver en la red/i });
    expect(link).toHaveAttribute("href", "https://instagram.com/p/capsula");

    // Metrics + "actualizado hace…"
    expect(screen.getByText("1.840")).toBeInTheDocument();
    expect(screen.getByText("1.210")).toBeInTheDocument();
    expect(screen.getByText("96")).toBeInTheDocument();
    expect(screen.getByText(/actualizado hace/i)).toBeInTheDocument();

    // Failed target error message
    expect(
      screen.getByText("El token de Threads venció; reconectá la cuenta."),
    ).toBeInTheDocument();

    // Agent sees NO admin buttons
    expect(screen.queryByRole("button", { name: /Reintentar/i })).toBeNull();
    expect(
      screen.queryByRole("button", { name: /Actualizar estadísticas/i }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: /Borrar/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /Editar/i })).toBeNull();
  });

  it("se actualiza solo mientras se está publicando", async () => {
    // Only the intervals are ours: the network keeps its own clock.
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    try {
      let reads = 0;
      let current: Publication = {
        ...PARTIAL_PUB,
        state: "publishing",
        content: "Primera lectura",
      };
      server.use(
        http.get("*/api/v1/accounts/1/publications/501", () => {
          reads += 1;
          return HttpResponse.json(current);
        }),
      );
      renderDetail({
        publication: { ...PARTIAL_PUB, state: "publishing" },
        isAdmin: true,
      });
      expect(await screen.findByText("Primera lectura")).toBeInTheDocument();
      expect(screen.getByText("Publicando")).toBeInTheDocument();

      current = { ...current, state: "partially_published" };
      await act(() => vi.advanceTimersByTimeAsync(5_000));
      expect(await screen.findByText("Publicada en parte")).toBeInTheDocument();
      expect(reads).toBe(2);

      // Settled: it isn't asked again.
      await act(() => vi.advanceTimersByTimeAsync(20_000));
      expect(reads).toBe(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("habilita Reintentar, Actualizar estadísticas y Borrar para un administrador, y avisa en qué redes se borra", async () => {
    let retried = false;
    let refreshed = false;
    let deleted = false;
    server.use(
      http.post("*/api/v1/accounts/1/publications/501/retry", () => {
        retried = true;
        return HttpResponse.json(PARTIAL_PUB);
      }),
      http.post("*/api/v1/accounts/1/publications/501/refresh_metrics", () => {
        refreshed = true;
        return HttpResponse.json(PARTIAL_PUB);
      }),
      http.delete("*/api/v1/accounts/1/publications/502", () => {
        deleted = true;
        return HttpResponse.json({});
      }),
    );

    const { unmount } = renderDetail({
      publication: PARTIAL_PUB,
      isAdmin: true,
    });

    fireEvent.click(await screen.findByRole("button", { name: /Reintentar/i }));
    await waitFor(() => expect(retried).toBe(true));

    fireEvent.click(
      screen.getByRole("button", { name: /Actualizar estadísticas/i }),
    );
    await waitFor(() => expect(refreshed).toBe(true));

    // What already went out can be deleted too: the confirmation says it is
    // taken down from Instagram, and that it stays up where it can't be.
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    fireEvent.click(screen.getByRole("button", { name: /Borrar/i }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(String(ask.mock.calls[0]?.[0])).toContain(
      "Ya salió en Instagram: se borra también de ahí.",
    );
    unmount();

    // A failed publication is deleted after the confirmation.
    ask.mockReturnValue(true);
    const onClose = vi.fn();
    renderDetail({ publication: FAILED_PUB, isAdmin: true, onClose });

    fireEvent.click(await screen.findByRole("button", { name: /Borrar/i }));
    await waitFor(() => expect(deleted).toBe(true));
    expect(onClose).toHaveBeenCalled();
  });
});
