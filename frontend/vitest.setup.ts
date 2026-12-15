import "@testing-library/jest-dom/vitest";
// Every language registered, as on the server: tests render in any of them.
import "@/lib/i18n/dictionaries";
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 4000 });

// jsdom has no ResizeObserver; the landing's canvases watch their size with it.
if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}

// Nor IntersectionObserver: the landing's animations wait for their section with it.
if (typeof globalThis.IntersectionObserver === "undefined") {
  globalThis.IntersectionObserver = class {
    readonly root = null;
    readonly rootMargin = "";
    readonly thresholds = [];
    observe() {}
    unobserve() {}
    disconnect() {}
    takeRecords() {
      return [];
    }
  } as unknown as typeof IntersectionObserver;
}

// Nor HTMLImageElement.decode: the landing's canvases wait for their images with it.
if (typeof HTMLImageElement !== "undefined" && typeof HTMLImageElement.prototype.decode !== "function") {
  HTMLImageElement.prototype.decode = () => Promise.resolve();
}

// jsdom has no matchMedia; GSAP (landing animations) calls it when it loads.
if (typeof window !== "undefined" && typeof window.matchMedia !== "function") {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}
