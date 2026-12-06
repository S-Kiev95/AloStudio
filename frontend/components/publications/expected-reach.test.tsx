import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ChannelExpected } from "@/lib/api/publications";

const answer: { data: ChannelExpected | undefined } = { data: undefined };

vi.mock("@/lib/api/publications", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  useChannelExpected: () => answer,
}));

import { ExpectedReach, expectedKind, hourIn } from "./expected-reach";

describe("expectedKind", () => {
  it("sigue lo que Instagram va a publicar", () => {
    expect(expectedKind("reels", [{ type: "video" }])).toBe("reel");
    expect(expectedKind("feed", [{ type: "image" }, { type: "image" }])).toBe("carousel");
    // A single video goes out as a reel.
    expect(expectedKind("feed", [{ type: "video" }])).toBe("reel");
    expect(expectedKind("feed", [{ type: "image" }])).toBe("image");
    expect(expectedKind("story", [{ type: "image" }])).toBeNull();
  });
});

describe("ExpectedReach", () => {
  beforeEach(() => {
    answer.data = undefined;
  });

  it("muestra el rango habitual del mismo tipo", () => {
    answer.data = {
      ready: true,
      posts: 12,
      same_kind: true,
      since: "2026-08-01",
      figures: {
        reach: { low: 230, mid: 340, high: 500 },
        interactions: { low: 4, mid: 7, high: 16 },
      },
    };
    render(<ExpectedReach accountId="1" channelId={5} kind="reel" />);

    expect(screen.getByText("Lo habitual para un reel en esta cuenta")).toBeInTheDocument();
    expect(screen.getByText("Alcance: unas 340 cuentas (entre 230 y 500)")).toBeInTheDocument();
    expect(screen.getByText("Interacciones: unas 7 (entre 4 y 16)")).toBeInTheDocument();
    expect(screen.queryByText(/Vistas/)).toBeNull();
    expect(screen.getByText(/últimas 12 publicaciones de este tipo/)).toBeInTheDocument();
  });

  it("dice cuántas faltan con poca historia", () => {
    answer.data = { ready: false, posts: 3, needed: 8 };
    render(<ExpectedReach accountId="1" channelId={5} kind="image" />);

    expect(screen.getByText(/hacen falta 8 publicaciones medidas; hay 3/)).toBeInTheDocument();
  });
});

describe("la mejor hora", () => {
  const ready = (best: "tarde" | null): ChannelExpected => ({
    ready: true,
    posts: 30,
    same_kind: true,
    figures: { reach: { low: 100, mid: 150, high: 220 } },
    hours: {
      ready: true,
      posts: 30,
      timezone: "America/Montevideo",
      best,
      slots: [
        { key: "manana", from: 7, to: 12, posts: 8, lift: -35 },
        { key: "tarde", from: 15, to: 19, posts: 9, lift: 40 },
        { key: "noche", from: 19, to: 24, posts: 13, lift: 5 },
      ],
    },
  });

  it("lee la hora en la zona de la cuenta", () => {
    // 12:30 UTC is 09:30 in Montevideo.
    expect(hourIn("2026-12-10T12:30:00Z", "America/Montevideo")).toBe(9);
    expect(hourIn("", "America/Montevideo")).toBeNull();
  });

  it("dice la mejor franja y avisa si la hora elegida cae en una floja", () => {
    answer.data = ready("tarde");
    render(
      <ExpectedReach
        accountId="1"
        channelId={5}
        kind="image"
        scheduledFor="2026-12-10T12:30:00Z"
      />,
    );

    expect(
      screen.getByText(/Mejor franja: de tarde \(15 a 19 h\).*un 40 % más/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/La hora elegida cae de mañana \(7 a 12 h\).*un 35 % menos/),
    ).toBeInTheDocument();
  });

  it("no dice nada de la hora sin una diferencia clara", () => {
    answer.data = ready(null);
    render(
      <ExpectedReach
        accountId="1"
        channelId={5}
        kind="image"
        scheduledFor="2026-12-10T23:30:00Z"
      />,
    );

    expect(screen.queryByText(/franja/)).toBeNull();
    expect(screen.queryByText(/hora elegida/)).toBeNull();
  });
});
