"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => {};

/**
 * Whether React has taken over the page: false in the HTML the server sends.
 * Until then nobody runs a form's `onSubmit` and the browser would send the
 * form on its own, reloading the page. A form that comes already drawn from
 * the server needs its button waiting for this, and `method="post"` for
 * whatever sends it without the button (a password manager, for one).
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
