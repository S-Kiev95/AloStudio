import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react";
import type { ReactElement } from "react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WebForm } from "@/components/instagram/web-form";

import ForgotPasswordPage from "./(auth)/forgot-password/page";
import LoginPage from "./(auth)/login/page";
import RegistroPage from "./(auth)/registro/page";
import { ResetForm } from "./(auth)/reset-password/reset-form";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));

type Case = {
  page: string;
  ui: ReactElement;
  /** What the person writes, by field. */
  typed: Record<string, string>;
  /** The option they pick, if there are any. */
  picked?: string;
  sends: { to: string; body: unknown };
};

const EMAIL = "ana@tiendasur.test";
const PASSWORD = "secreto123";

// The forms the server sends already drawn: on the rest, React is there first.
const CASES: Case[] = [
  {
    page: "/login",
    ui: <LoginPage />,
    typed: { email: EMAIL, password: PASSWORD },
    sends: { to: "/api/auth/login", body: { email: EMAIL, password: PASSWORD } },
  },
  {
    page: "/registro",
    ui: <RegistroPage />,
    typed: {
      account_name: "Tienda Sur",
      user_full_name: "Ana Pérez",
      email: EMAIL,
      password: PASSWORD,
      passwordConfirmation: PASSWORD,
    },
    sends: {
      to: "/api/auth/signup",
      body: {
        account_name: "Tienda Sur",
        user_full_name: "Ana Pérez",
        email: EMAIL,
        password: PASSWORD,
      },
    },
  },
  {
    page: "/forgot-password",
    ui: <ForgotPasswordPage />,
    typed: { email: EMAIL },
    sends: { to: "/api/auth/forgot-password", body: { email: EMAIL } },
  },
  {
    page: "/reset-password",
    ui: <ResetForm token="tok" />,
    typed: { password: PASSWORD, passwordConfirmation: PASSWORD },
    sends: {
      to: "/api/auth/reset-password",
      body: { token: "tok", password: PASSWORD, passwordConfirmation: PASSWORD },
    },
  },
  {
    page: "/f/[token]",
    ui: (
      <WebForm
        token="tok"
        form={{
          title: "Turnos",
          intro: null,
          questions: [
            { key: "a", type: "text", label: "Nombre", help: null, required: true, options: [] },
            { key: "b", type: "email", label: "Correo", help: null, required: true, options: [] },
            { key: "c", type: "choice", label: "Horario", help: null, required: false, options: ["Mañana", "Tarde"] },
          ],
        }}
      />
    ),
    typed: { "q-a": "Ana Pérez", "q-b": EMAIL },
    picked: "Tarde",
    sends: {
      to: "/public/forms/tok",
      body: { answers: { a: "Ana Pérez", b: EMAIL, c: 1 } },
    },
  },
];

describe.each(CASES)("$page, antes de que la página esté lista", ({ ui, typed, picked, sends }) => {
  const sent: Array<{ to: string; body: unknown }> = [];
  let container: HTMLElement;
  let page: ReactElement;

  const form = () => container.querySelector("form")!;
  const button = () => form().querySelector<HTMLButtonElement>("button[type=submit]")!;
  const field = (name: string) => form().elements.namedItem(name) as HTMLInputElement;

  beforeEach(() => {
    sent.length = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (to: string, init?: RequestInit) => {
        if (init?.method === "POST") sent.push({ to, body: JSON.parse(String(init.body)) });
        return Response.json({});
      }),
    );
    page = <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>;
    container = document.createElement("div");
    document.body.replaceChildren(container);
    container.innerHTML = renderToString(page);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("el botón espera, y si algo lo manda igual va por POST", () => {
    expect(button()).toBeDisabled();
    expect(form().method).toBe("post");
  });

  it("lo ya escrito sigue ahí y es lo que se manda", async () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => {});
    for (const [name, value] of Object.entries(typed)) field(name).value = value;
    const option = [...form().querySelectorAll("label")].find((l) => l.textContent === picked);
    option?.click();

    render(page, { container, hydrate: true });

    expect(button()).toBeEnabled();
    for (const [name, value] of Object.entries(typed)) expect(field(name).value).toBe(value);
    fireEvent.click(button());
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].to).toContain(sends.to);
    expect(sent[0].body).toEqual(sends.body);
    expect(errors).not.toHaveBeenCalled();
    errors.mockRestore();
  });
});
