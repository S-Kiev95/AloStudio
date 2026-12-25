"use client";

import { type ReactNode, use } from "react";

/** Resolves once all of the page has arrived, if it was still arriving. */
const arrival =
  typeof document !== "undefined" && document.readyState === "loading"
    ? new Promise<void>((resolve) => {
        document.addEventListener("DOMContentLoaded", () => resolve(), { once: true });
      })
    : null;

/**
 * Root of the public pages. It waits for the whole page before coming to life:
 * on a repeat visit the code is there earlier, and React 19.2 may then lose its
 * place and make the page again, with the brand sign lighting up twice. The
 * React in Next 16 fixes it: from then on a plain <div> will do.
 */
export function PublicPage({ children }: { children: ReactNode }) {
  if (arrival && document.readyState === "loading") use(arrival);
  return <div className="min-h-screen overflow-x-clip">{children}</div>;
}
