import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FeatureIndex } from "./feature-index";

const ITEMS = [
  { id: "bandeja", label: "Bandeja unificada", icon: <svg /> },
  { id: "ia", label: "IA y conocimiento", icon: <svg /> },
];

describe("FeatureIndex", () => {
  let notify: IntersectionObserverCallback | null = null;
  let observed: string[] = [];
  let sections: HTMLElement[] = [];

  beforeEach(() => {
    notify = null;
    observed = [];
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: IntersectionObserverCallback) {
          notify = callback;
        }
        observe(el: Element) {
          observed.push(el.id);
        }
        unobserve() {}
        disconnect() {}
        takeRecords() {
          return [];
        }
      },
    );
    sections = ITEMS.map((item) => {
      const section = document.createElement("section");
      section.id = item.id;
      document.body.appendChild(section);
      return section;
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    sections.forEach((section) => section.remove());
  });

  it("enlaza cada módulo y enciende el que se está leyendo", () => {
    render(<FeatureIndex label="Módulos" items={ITEMS} />);

    const ia = screen.getByRole("link", { name: "IA y conocimiento" });
    const bandeja = screen.getByRole("link", { name: "Bandeja unificada" });
    expect(ia).toHaveAttribute("href", "#ia");
    expect(observed).toEqual(["bandeja", "ia"]);
    expect(ia).not.toHaveAttribute("aria-current");

    act(() => {
      notify?.(
        [
          {
            isIntersecting: true,
            target: document.getElementById("ia") as HTMLElement,
          } as unknown as IntersectionObserverEntry,
        ],
        {} as IntersectionObserver,
      );
    });

    expect(ia).toHaveAttribute("aria-current", "location");
    expect(bandeja).not.toHaveAttribute("aria-current");
  });

  it("sin IntersectionObserver queda como enlaces comunes", () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    render(<FeatureIndex label="Módulos" items={ITEMS} />);

    expect(screen.getAllByRole("link")).toHaveLength(2);
    expect(observed).toEqual([]);
  });
});
