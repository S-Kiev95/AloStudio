"use client";

import { type RefObject, useEffect, useState } from "react";

import { isCompiling } from "@/lib/webgl";

/** Breather between one start and the next, for the page to paint and scroll. */
const BREAK_MS = 100;
/** What a break takes at most on a calm page, and how long since it scrolled. */
const CALM_MS = 300;
/** From a start until its shaders are being compiled. */
const SETUP_MS = 100;
/** For browsers that don't tell when the page was painted. */
const PAINT_LIMIT_MS = 10_000;

type Waiting = { element: Element | null; start: () => void };
let waiting: Waiting[] = [];
let startedAt = 0;
let scrolledAt = 0;
const onScroll = () => {
  scrolledAt = performance.now();
};

/** Pixels from the element to what is on screen. */
const distance = (element: Element | null) => {
  // The page's background: on screen too, but after the rest.
  if (!element) return 0.5;
  const { top, bottom } = element.getBoundingClientRect();
  return Math.max(top - window.innerHeight, -bottom, 0);
};
const isOnScreen = ({ element }: Waiting) => distance(element) < 1;

/** Whether something on screen is still getting ready. */
export const isStarting = () =>
  isCompiling() || performance.now() < startedAt + SETUP_MS || waiting.some(isOnScreen);

/** Whether the page is still painting, lighting its sign or compiling shaders. */
const isBusy = () =>
  isCompiling() ||
  document.querySelector(".neon-wordmark-ignite") !== null ||
  (!performance.getEntriesByName("first-contentful-paint").length && performance.now() < PAINT_LIMIT_MS);

async function startAll() {
  while (waiting.length) {
    const from = performance.now();
    await new Promise((resolve) => setTimeout(resolve, BREAK_MS));
    // Frames stop coming while the graphics card is busy, and a start would
    // stop the page until it is free.
    for (let i = 0; i < 2; i += 1) await new Promise(requestAnimationFrame);
    const now = performance.now();
    const calm = now < from + CALM_MS && now > scrolledAt + CALM_MS;
    waiting = waiting
      .filter(({ element }) => !element || element.isConnected)
      .sort((a, b) => distance(a.element) - distance(b.element));
    if (!waiting.length || isBusy() || !(calm || isOnScreen(waiting[0]))) continue;
    startedAt = now;
    waiting.shift()?.start();
  }
}

/**
 * Resolves when the element may start its 3D or shaders: one at a time, the
 * nearest to the screen first, and those out of it only while nobody scrolls.
 * All of them starting along with the page froze the landing for seconds, with
 * the brand sign half lit. No element means the page's background.
 */
export function startTurn(element: Element | null): Promise<void> {
  return new Promise((start) => {
    waiting.push({ element, start });
    if (waiting.length > 1) return;
    window.addEventListener("scroll", onScroll, { passive: true });
    void startAll();
  });
}

/** `startTurn` as a flag. */
export function useStartTurn(ref?: RefObject<Element | null>): boolean {
  const [started, setStarted] = useState(false);

  useEffect(() => {
    void startTurn(ref?.current ?? null).then(() => setStarted(true));
  }, [ref]);

  return started;
}
