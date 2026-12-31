import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Portal } from "@/lib/api/portals";

vi.mock("@/lib/i18n/server", () => ({ getT: async () => (key: string) => key }));

import { PortalHeader } from "./portal-header";

const portal = (logo_url: string | null) =>
  ({ name: "Docs", slug: "docs", color: null, homepage_link: null, logo_url }) as Portal;

describe("PortalHeader", () => {
  it("shows the logo, or the initial of a portal without one", async () => {
    const { container, unmount } = render(
      await PortalHeader({ portal: portal("/api/backend/hc/docs/logo?v=abc") }),
    );
    expect(container.querySelector("img")).toHaveAttribute(
      "src",
      "/api/backend/hc/docs/logo?v=abc",
    );
    expect(screen.queryByText("D")).toBeNull();
    unmount();

    render(await PortalHeader({ portal: portal(null) }));
    expect(screen.getByText("D")).toBeInTheDocument();
  });
});
