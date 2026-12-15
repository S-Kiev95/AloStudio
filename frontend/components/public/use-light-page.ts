"use client";

import { useEffect, useState } from "react";

/**
 * Whether the page is in the light theme, read from the `light` class that
 * next-themes puts on `<html>` (as the neon wordmark does). The landing's
 * WebGL pieces use it to switch their palette.
 */
export function useLightPage() {
  const [light, setLight] = useState(false);
  useEffect(() => {
    const root = document.documentElement;
    const read = () => setLight(root.classList.contains("light"));
    read();
    const observer = new MutationObserver(read);
    observer.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);
  return light;
}
