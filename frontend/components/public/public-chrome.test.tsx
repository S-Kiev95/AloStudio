import { render, screen } from "@testing-library/react";
import { isValidElement, type ReactElement, type ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { LANDING } from "@/lib/i18n/landing";

import { PillNav } from "./pill-nav";
import { PublicHeader } from "./public-chrome";
import { PublicLanguage } from "./public-language";

type AnyElement = ReactElement<Record<string, unknown>>;

/** The first element of `type` in a tree of elements, without rendering it. */
function findElement(node: ReactNode, type: unknown): AnyElement | null {
  if (Array.isArray(node)) {
    for (const child of node) {
      const found = findElement(child, type);
      if (found) return found;
    }
    return null;
  }
  if (!isValidElement<Record<string, unknown>>(node)) return null;
  if (node.type === type) return node;
  return findElement(node.props.children as ReactNode, type);
}

/** A component (function, forwardRef, memo…), as opposed to an element or data. */
const isComponent = (value: unknown) =>
  typeof value === "function" ||
  (typeof value === "object" && value !== null && "$$typeof" in value && !isValidElement(value));

describe("PublicHeader", () => {
  it("hands the menu data, not components", () => {
    // A component passed from this Server Component reaches the client menu
    // as a reference to its module. When that code is still loading as the
    // page's data arrives, React waits inside the menu's wrapper <div>, redoes
    // it on resuming, matches it against the <nav> inside and throws the
    // whole page's HTML away (minified React error #418).
    const menu = findElement(
      PublicHeader({
        active: "pricing",
        locale: "es",
        urlLocale: null,
        text: LANDING.es.chrome,
      }), PillNav);
    expect(menu).not.toBeNull();
    const components = Object.entries(menu!.props)
      .filter(([, value]) => isComponent(value))
      .map(([name]) => name);
    expect(components).toEqual([]);
  });

  it("keeps its blur on a layer of its own, and its color on the header", () => {
    // With the blur on the header itself, the open menu could only blur the
    // header: the sign and the text behind it would cross its links. Without a
    // color of its own, the strip by the clock on the iPhone doesn't follow the
    // theme button.
    const header = PublicHeader({ locale: "es", urlLocale: null, text: LANDING.es.chrome });
    const classes = String((header as AnyElement).props.className).split(" ");
    expect(classes.filter((name) => name.startsWith("backdrop-"))).toEqual([]);
    expect(classes).toContain("before:backdrop-blur-md");
    expect(classes).toContain("bg-bg/80");
  });

  it("gives the language button no blur of its own", () => {
    // It falls in the middle of the header on phones, where iPhone Safari looks
    // for the color of the strip by the clock: with a blur there, the strip
    // keeps the first theme it saw.
    render(<PublicLanguage locale="es" path="/" />);
    expect(screen.getByRole("combobox")).toHaveClass("backdrop-filter-none");
  });
});
