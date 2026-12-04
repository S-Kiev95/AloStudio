/**
 * Panel errors to GlitchTip, through the backend (which holds the DSN and
 * scrubs what we send). Only the route travels, never the query string,
 * and each distinct error goes once per page load.
 */
const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api/backend";

export type ErrorSource = "boundary" | "window" | "promise";

/** Browser noise that isn't a bug of ours. */
const IGNORED = [/ResizeObserver loop/, /^Script error\.?$/];

const sent = new Set<string>();

export function reportClientError(error: unknown, source: ErrorSource): void {
  if (typeof window === "undefined") return;
  const err = error instanceof Error ? error : new Error(String(error ?? "unknown"));
  const message = (err.message || err.name || "unknown").slice(0, 1000);
  if (IGNORED.some((re) => re.test(message))) return;
  const key = `${source}:${message}`;
  if (sent.has(key)) return;
  sent.add(key);
  const digest = (err as Error & { digest?: string }).digest;
  void fetch(`${BASE}/api/v1/client_errors`, {
    method: "POST",
    keepalive: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      stack: err.stack?.slice(0, 8000) ?? null,
      path: window.location.pathname.slice(0, 500),
      source,
      digest: digest ?? null,
    }),
  }).catch(() => {});
}

/** Uncaught errors and rejected promises nobody handled. Returns the undo. */
export function listenForClientErrors(): () => void {
  const onError = (e: ErrorEvent) => reportClientError(e.error ?? e.message, "window");
  const onRejection = (e: PromiseRejectionEvent) => reportClientError(e.reason, "promise");
  window.addEventListener("error", onError);
  window.addEventListener("unhandledrejection", onRejection);
  return () => {
    window.removeEventListener("error", onError);
    window.removeEventListener("unhandledrejection", onRejection);
  };
}

/** For tests. */
export function _resetReportedErrors(): void {
  sent.clear();
}
