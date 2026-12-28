import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, beforeAll, expect, it, vi } from "vitest";

import { SecurityView } from "./security-view";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const sent: unknown[] = [];
const server = setupServer(
  http.put("*/api/v1/profile", async ({ request }) => {
    sent.push(await request.json());
    return HttpResponse.json({ data: { id: 1 } });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterAll(() => server.close());

it("changes the password for one the backend takes", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SecurityView />
    </QueryClientProvider>,
  );
  const choose = (password: string) => {
    for (const [field, value] of [
      [/^Contraseña actual/, "vieja1234"],
      [/^Contraseña nueva/, password],
      [/^Repetir contraseña nueva/, password],
    ] as const) {
      fireEvent.change(screen.getByLabelText(field), { target: { value } });
    }
    fireEvent.click(screen.getByRole("button", { name: "Actualizar contraseña" }));
  };

  // 72 bytes at most, and each of these is two.
  for (const password of ["corta12", "ñ".repeat(37)]) {
    choose(password);
    expect(await screen.findByRole("alert")).toHaveTextContent("entre 8 y 72 caracteres");
  }
  expect(sent).toEqual([]);

  choose("nueva1234");
  expect(await screen.findByText(/En otros dispositivos hay que volver a entrar/)).toBeInTheDocument();
  expect(sent).toHaveLength(1);
  // The live channel changed with it.
  expect(refresh).toHaveBeenCalledOnce();
});
