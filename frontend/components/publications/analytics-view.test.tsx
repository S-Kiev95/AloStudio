import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { Analytics, Channel } from "@/lib/api/publications";

import { PublicationsAnalyticsView } from "./analytics-view";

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

const ANALYTICS_DATA: Analytics = {
  from: "2026-09-29",
  to: "2026-10-29",
  totals: {
    posts: 8,
    views: 12500,
    reach: 9400,
    likes: 0,
    comments: 14,
    // interactions, shares, saves intentionally omitted -> must render "—", NOT "0"
  },
  channels: [
    {
      channel: IG_CHANNEL,
      posts: 8,
      followers: 4200,
      followers_change: 135,
      metrics: {
        views: 12500,
        reach: 9400,
        likes: 0,
        comments: 14,
      },
      series: [
        { date: "2026-10-27", followers: 4100, reach: 3100, views: 4000 },
        { date: "2026-10-28", followers: 4200, reach: 6300, views: 8500 },
      ],
    },
  ],
  top_posts: [
    {
      publication_id: 77,
      target_id: 88,
      channel: IG_CHANNEL,
      content: "Lanzamiento de primavera en tienda",
      permalink: "https://instagram.com/p/primavera",
      published_at: "2026-10-25T15:00:00Z",
      metrics: {
        views: 7200,
        reach: 5100,
        likes: 340,
      },
    },
  ],
};

const server = setupServer(
  http.get("*/api/v1/accounts/1/publications/channels", () =>
    HttpResponse.json([IG_CHANNEL]),
  ),
  http.get("*/api/v1/accounts/1/publications/analytics", () =>
    HttpResponse.json(ANALYTICS_DATA),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderAnalytics() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <PublicationsAnalyticsView accountId="1" />
    </QueryClientProvider>,
  );
}

describe("PublicationsAnalyticsView", () => {
  it("muestra el estado vacío con Instagram y Facebook y botón al calendario cuando no hay canales", async () => {
    let analyticsCalled = false;
    server.use(
      http.get("*/api/v1/accounts/1/publications/channels", () =>
        HttpResponse.json([]),
      ),
      http.get("*/api/v1/accounts/1/publications/analytics", () => {
        analyticsCalled = true;
        return HttpResponse.json(ANALYTICS_DATA);
      }),
    );

    renderAnalytics();

    const empty = await screen.findByTestId("analytics-empty-state");
    expect(empty).toHaveTextContent("Todavía no hay estadísticas para mostrar");
    expect(empty).toHaveTextContent("Instagram");
    expect(empty).toHaveTextContent("Facebook");

    const calLink = within(empty).getByRole("link", {
      name: /Ir al calendario para agregar canales/i,
    });
    expect(calLink).toHaveAttribute("href", "/accounts/1/publications");
    expect(analyticsCalled).toBe(false);
  });

  it("muestra tarjetas de totales, '—' para cifras ausentes (y '0' cuando viene 0), desglose por canal y mejores publicaciones", async () => {
    renderAnalytics();

    const postsCard = await screen.findByTestId("total-card-posts");
    expect(postsCard).toHaveTextContent("8");

    expect(screen.getByTestId("total-card-views")).toHaveTextContent(
      "12.500",
    );
    expect(screen.getByTestId("total-card-reach")).toHaveTextContent(
      "9.400",
    );
    // Explicit 0 stays "0"
    expect(screen.getByTestId("total-card-likes")).toHaveTextContent("0");

    // Absent keys render "—", never "0"
    expect(screen.getByTestId("total-card-interactions")).toHaveTextContent("—");
    expect(screen.getByTestId("total-card-shares")).toHaveTextContent("—");
    expect(screen.getByTestId("total-card-saves")).toHaveTextContent("—");

    // Cadence notice required by contract
    expect(
      screen.getByText(/03:47 UTC/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Los totales no incluyen/)).toBeNull();

    // Channel followers + variation + daily bars + top post link
    expect(screen.getByText("4.200")).toBeInTheDocument();
    expect(screen.getByText(/\+135/)).toBeInTheDocument();
    expect(
      screen.getByText("Lanzamiento de primavera en tienda"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Ver publicación/i }),
    ).toHaveAttribute("href", "https://instagram.com/p/primavera");
  });

  it("avisa qué red quedó fuera de los totales", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/publications/analytics", () =>
        HttpResponse.json({ ...ANALYTICS_DATA, not_in_totals: ["youtube"] }),
      ),
    );
    renderAnalytics();
    expect(await screen.findByText(/Los totales no incluyen YouTube:/)).toBeInTheDocument();
  });

  it("dibuja en cada canal solo lo que su red informó", async () => {
    server.use(
      http.get("*/api/v1/accounts/1/publications/analytics", () =>
        HttpResponse.json({
          ...ANALYTICS_DATA,
          channels: [
            {
              ...ANALYTICS_DATA.channels[0],
              // Like YouTube: no reach, and the last day's views not known yet.
              series: [
                { date: "2026-10-26", followers: 610, views: 40 },
                { date: "2026-10-27", followers: 612, views: 55 },
                { date: "2026-10-28", followers: 612 },
              ],
            },
          ],
        }),
      ),
    );
    const { container } = renderAnalytics();
    expect(await screen.findByRole("button", { name: "Vistas" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.queryByRole("button", { name: "Alcance" })).toBeNull();
    expect(container.querySelector("[data-readout]")).toHaveTextContent(/27 oct/);
  });

  it("pide el período como instantes: de la medianoche local de hace 29 días a la de mañana", async () => {
    let requested: URL | null = null;
    server.use(
      http.get("*/api/v1/accounts/1/publications/analytics", ({ request }) => {
        requested = new URL(request.url);
        return HttpResponse.json(ANALYTICS_DATA);
      }),
    );

    renderAnalytics();
    await screen.findByTestId("total-card-posts");

    // The backend reads `to` as exclusive: today has to fall inside it.
    const now = new Date();
    const from = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 29);
    const to = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    expect(requested!.searchParams.get("from")).toBe(from.toISOString());
    expect(requested!.searchParams.get("to")).toBe(to.toISOString());
  });
});

describe("PublicationsAnalyticsView forecasts (F18)", () => {
  function isoDaysAgo(n: number): string {
    const d = new Date();
    d.setDate(d.getDate() - n);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  it("adds the channel's coming days and how its forecasts did", async () => {
    const todayUtc = Date.UTC(
      new Date().getFullYear(),
      new Date().getMonth(),
      new Date().getDate(),
    );
    server.use(
      http.get("*/api/v1/accounts/1/publications/analytics", () =>
        HttpResponse.json({
          ...ANALYTICS_DATA,
          channels: [
            {
              ...ANALYTICS_DATA.channels[0],
              series: [
                { date: isoDaysAgo(2), reach: 3100, views: 4000 },
                { date: isoDaysAgo(1), reach: 2900, views: 3800 },
              ],
            },
          ],
        }),
      ),
      http.get("*/api/v1/accounts/1/forecasts", () =>
        HttpResponse.json({
          enabled: true,
          forecasts: {},
          channels: {
            "10": {
              reach: {
                metric: "channel_reach",
                subject: "10",
                status: "ready",
                step: "day",
                timezone: "UTC",
                computed_at: new Date().toISOString(),
                history_points: 60,
                min_history_days: 28,
                model_error: 120,
                baseline_error: 180,
                accuracy: { days: 20, in_band: 17, model_error: 120.4, baseline_error: 181 },
                points: [0, 1, 2].map((d) => ({
                  t: todayUtc / 1000 + d * 86_400,
                  p10: 2500,
                  p50: 3000,
                  p90: 3500,
                })),
              },
            },
          },
        }),
      ),
    );
    const { container } = renderAnalytics();
    expect(
      await screen.findByText(
        "Aciertos del último mes: lo real cayó dentro de la banda 17 de 20 días · error medio 120,4 por día (repetir la semana anterior: 181).",
      ),
    ).toBeInTheDocument();
    expect(container.querySelector('[data-forecast-days="3"]')).not.toBeNull();
  });
});
