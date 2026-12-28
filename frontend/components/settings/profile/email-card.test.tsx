import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, beforeAll, expect, it, vi } from "vitest";

import { EmailCard } from "./email-card";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

let email = "me@example.com";
const refused = (code: string) => HttpResponse.json({ code }, { status: 422 });

const server = setupServer(
  http.get("*/api/v1/profile", () =>
    HttpResponse.json({ data: { id: 1, name: "Me", email } }),
  ),
  http.post<never, { email: string; current_password: string }>(
    "*/api/v1/profile/email",
    async ({ request }) => {
      const asked = await request.json();
      expect(asked.email).toBe("new@example.com");
      return asked.current_password === "secreta123"
        ? HttpResponse.json({ challenge: "reto" })
        : refused("wrong_password");
    },
  ),
  http.put<never, { challenge: string; code: string }>(
    "*/api/v1/profile/email",
    async ({ request }) => {
      const { challenge, code } = await request.json();
      if (challenge !== "reto" || code !== "123456") return refused("wrong_code");
      email = "new@example.com";
      return HttpResponse.json({ data: { id: 1, name: "Me", email } });
    },
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterAll(() => server.close());

const click = (name: string) =>
  fireEvent.click(screen.getByRole("button", { name }));
const write = (field: HTMLElement, value: string) =>
  fireEvent.change(field, { target: { value } });

it("changes the email with the code that reached it", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <EmailCard />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("me@example.com")).toBeInTheDocument();
  click("Cambiar email");

  write(screen.getByLabelText(/Email nuevo/), " new@example.com ");
  const password = screen.getByLabelText(/Contraseña actual/, { selector: "input" });
  write(password, "otra");
  click("Enviar código");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "La contraseña actual no es correcta.",
  );
  write(password, "secreta123");
  click("Enviar código");

  const code = await screen.findByLabelText(/Código de 6 números/);
  expect(screen.getByText(/mandamos a new@example\.com/)).toBeInTheDocument();
  // As it comes when copied from the mail.
  write(code, " 6 5 4 3 2 1 ");
  expect(code).toHaveValue("654321");
  click("Confirmar");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "El código no es correcto o ya venció.",
  );
  expect(refresh).not.toHaveBeenCalled();
  write(code, "123456");
  click("Confirmar");

  expect(await screen.findByRole("status")).toHaveTextContent("ahora entrás con este email");
  expect(await screen.findByText("new@example.com")).toBeInTheDocument();
  expect(refresh).toHaveBeenCalledOnce();
});
