import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { _resetReportedErrors, listenForClientErrors, reportClientError } from "./report-error";

describe("reportClientError", () => {
  const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));

  beforeEach(() => {
    _resetReportedErrors();
    fetchMock.mockClear();
    vi.stubGlobal("fetch", fetchMock);
    window.history.pushState({}, "", "/accounts/1/contacts?q=ana@ejemplo.com");
  });
  afterEach(() => vi.unstubAllGlobals());

  function body(call = 0) {
    const init = (fetchMock.mock.calls[call] as unknown as [string, RequestInit])[1];
    return JSON.parse(init.body as string);
  }

  it("sends the error with the route only, never the query", () => {
    reportClientError(new Error("se rompió"), "boundary");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe("/api/backend/api/v1/client_errors");
    expect(body()).toMatchObject({ message: "se rompió", path: "/accounts/1/contacts", source: "boundary" });
    expect(JSON.stringify(body())).not.toContain("ana@ejemplo.com");
  });

  it("sends each distinct error once and skips browser noise", () => {
    reportClientError(new Error("igual"), "window");
    reportClientError(new Error("igual"), "window");
    reportClientError(new Error("ResizeObserver loop limit exceeded"), "window");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("catches uncaught errors and unhandled rejections", () => {
    const stop = listenForClientErrors();
    window.dispatchEvent(new ErrorEvent("error", { error: new Error("sin atrapar") }));
    const rejection = new Event("unhandledrejection") as PromiseRejectionEvent;
    Object.defineProperty(rejection, "reason", { value: "promesa caída" });
    window.dispatchEvent(rejection);
    const remove = vi.spyOn(window, "removeEventListener");
    stop();
    expect(remove).toHaveBeenCalledWith("error", expect.any(Function));
    expect(remove).toHaveBeenCalledWith("unhandledrejection", expect.any(Function));
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(body(0)).toMatchObject({ message: "sin atrapar", source: "window" });
    expect(body(1)).toMatchObject({ message: "promesa caída", source: "promise" });
  });
});
