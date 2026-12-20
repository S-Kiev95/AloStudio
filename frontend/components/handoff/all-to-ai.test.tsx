import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";

import { ConfirmDialogProvider } from "@/components/ui/confirm-dialog";

import { AllToAi } from "./all-to-ai";

let role = 1;
let state: Record<string, unknown>;
let started = 0;

const server = setupServer(
  http.get("*/profile", () =>
    HttpResponse.json({
      data: { id: 1, name: "A", email: "a@a.com", accounts: [{ id: 1, name: "X", role }] },
    }),
  ),
  http.get("*/all_to_ai", () => HttpResponse.json(state)),
  http.post("*/all_to_ai", () => {
    started += 1;
    state = { ...state, run: { running: true, total: 12, done: 3, failed: 0 } };
    return HttpResponse.json(state);
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  role = 1;
  started = 0;
  state = { available: true, pending: 12, run: null };
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function show() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ConfirmDialogProvider>
        <AllToAi accountId="1" />
      </ConfirmDialogProvider>
    </QueryClientProvider>,
  );
  return qc;
}

describe("AllToAi", () => {
  it("asks first and then shows the progress", async () => {
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Pasar a la AI todo" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(started).toBe(0);
    fireEvent.click(within(dialog).getByRole("button", { name: "Pasar a la AI todo" }));
    expect(await screen.findByText("Pasando a la IA: 3 de 12")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pasar a la AI todo" })).toBeDisabled();
    expect(started).toBe(1);
  });

  it("says when the AI has them all, and how many Meta refused", async () => {
    state = { available: true, pending: 0, run: null };
    const qc = show();
    expect(await screen.findByText("La IA ya las tiene todas.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pasar a la AI todo" })).toBeDisabled();
    qc.setQueryData(["all-to-ai", "1"], {
      available: true,
      pending: 2,
      run: { running: false, total: 5, done: 3, failed: 2 },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("2");
    expect(screen.getByRole("button", { name: "Pasar a la AI todo" })).toBeEnabled();
  });

  it("is not there for an agent or without an AI", async () => {
    role = 0;
    let qc = show();
    await waitFor(() => expect(qc.getQueryData(["profile"])).toBeTruthy());
    expect(screen.queryByRole("button")).toBeNull();
    role = 1;
    state = { available: false, pending: 0, run: null };
    qc = show();
    await waitFor(() => expect(qc.getQueryData(["all-to-ai", "1"])).toBeTruthy());
    expect(screen.queryByRole("button")).toBeNull();
  });
});
