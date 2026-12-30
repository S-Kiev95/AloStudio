import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LANDING } from "@/lib/i18n/landing";

import { NetworkRelay } from "./network-relay";

describe("NetworkRelay", () => {
  it("goes from the assistants and the web panel to AloStudio, and on to its networks", () => {
    const { relay, carousel } = LANDING.es;
    const { container } = render(<NetworkRelay text={relay} networks={carousel} />);
    const names = (label: string) =>
      within(screen.getByRole("list", { name: label }))
        .getAllByRole("listitem")
        .map((li) => li.textContent);
    expect(names(relay.managers)).toEqual(["Claude", "Gemini", relay.web, "ChatGPT", "Grok"]);
    expect(screen.getByRole("img", { name: "AloStudio" })).toBeInTheDocument();
    expect(names(carousel.label)).toEqual([
      `TikTok${carousel.uses.tiktok}`,
      `WhatsApp${carousel.uses.whatsapp}`,
      `Instagram${carousel.uses.instagram}`,
      `X${carousel.uses.x}`,
      `LinkedIn${carousel.uses.linkedin}`,
    ]);
    expect(screen.getByText(relay.caption)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();

    // Every dot goes the right way: into AloStudio on one side, out on the
    // other, across and (on phones) down.
    const starts = [...container.querySelectorAll("svg[aria-hidden][preserveAspectRatio]")].map((svg) =>
      new Set([...svg.querySelectorAll("path")].map((p) => p.getAttribute("d")?.split("C")[0])).size,
    );
    expect(starts).toEqual([5, 5, 1, 1]);
  });
});
