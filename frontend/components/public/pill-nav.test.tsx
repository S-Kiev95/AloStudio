import { render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PillNav } from "./pill-nav";

const MENU = (
  <PillNav
    logo={<span />}
    items={[
      { href: "/#funciones", label: "Funciones" },
      { href: "/precios", label: "Precios" },
    ]}
  />
);

/** jsdom has no layout: how wide the links are and how much room they get. */
function widths({ links, room }: { links: number; room: number }) {
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(links);
  vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(room);
}

const links = () => screen.queryAllByRole("link", { name: /Funciones|Precios/ }).map((link) => link.textContent);
const menuButton = () => screen.queryByRole("button", { name: "Abrir menú" });

afterEach(() => vi.restoreAllMocks());

describe("PillNav", () => {
  it("sends the links and the menu button from the server, for the stylesheet to pick", () => {
    // The server doesn't know the width. With the links alone, a phone showed
    // them on top of the header's buttons until the JavaScript arrived.
    document.body.innerHTML = renderToString(MENU);
    expect(screen.getByRole("navigation")).toHaveAttribute("data-unmeasured");
    expect(links()).toHaveLength(2);
    expect(menuButton()).toBeInTheDocument();
  });

  it.each([
    { fit: "don't fit", room: 300, kept: 0 },
    { fit: "fit", room: 900, kept: 2 },
  ])("takes over from the server's HTML when the links $fit", ({ room, kept }) => {
    widths({ links: 400, room });
    const errors = vi.spyOn(console, "error").mockImplementation(() => {});
    const container = document.createElement("div");
    document.body.replaceChildren(container);
    container.innerHTML = renderToString(MENU);
    render(MENU, { container, hydrate: true });
    expect(screen.getByRole("navigation")).not.toHaveAttribute("data-unmeasured");
    expect(links()).toHaveLength(kept);
    expect(Boolean(menuButton())).toBe(kept === 0);
    expect(errors).not.toHaveBeenCalled();
  });
});
