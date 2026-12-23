import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LANDING } from "@/lib/i18n/landing";

import { NetworkRelay } from "./network-relay";

describe("NetworkRelay", () => {
  it("goes from AloStudio to TikTok, WhatsApp, Instagram, X and LinkedIn, with what each does", () => {
    const text = LANDING.es.carousel;
    const { container } = render(<NetworkRelay text={text} />);
    const group = screen.getByRole("group", { name: text.label });
    expect(within(group).getByRole("img", { name: "AloStudio" })).toBeInTheDocument();
    expect(within(group).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      `TikTok${text.uses.tiktok}`,
      `WhatsApp${text.uses.whatsapp}`,
      `Instagram${text.uses.instagram}`,
      `X${text.uses.x}`,
      `LinkedIn${text.uses.linkedin}`,
    ]);
    // A wire, its dots and their halo for each one; nothing to press.
    expect(container.querySelectorAll("g path")).toHaveLength(15);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
