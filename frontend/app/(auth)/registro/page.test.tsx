import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import RegistroPage from "./page";

const push = vi.fn();
const refresh = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, refresh }),
}));

const server = setupServer(
  http.get("*/api/v1/installation/public", () =>
    HttpResponse.json({ signup_enabled: true, multitenant: true }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  window.history.replaceState(null, "", "/registro");
  push.mockClear();
  refresh.mockClear();
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderRegistro() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <RegistroPage />
    </QueryClientProvider>,
  );
}

function fillAndSubmit(repeated = "secreto123") {
  fireEvent.change(screen.getByLabelText(/Nombre de la empresa/i), {
    target: { value: "Tienda Sur" },
  });
  fireEvent.change(screen.getByLabelText(/Tu nombre/i), {
    target: { value: "Ana Pérez" },
  });
  fireEvent.change(screen.getByLabelText(/Email/i), {
    target: { value: "ana@tiendasur.test" },
  });
  fireEvent.change(screen.getByLabelText(/^Contraseña/, { selector: "input" }), {
    target: { value: "secreto123" },
  });
  fireEvent.change(screen.getByLabelText(/^Repetir contraseña/, { selector: "input" }), {
    target: { value: repeated },
  });
  fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));
}

describe("RegistroPage", () => {
  it("muestra el aviso de confirmación por correo y permite reenviarlo", async () => {
    let resentTo: string | null = null;
    server.use(
      http.post("*/api/auth/signup", () =>
        HttpResponse.json({ email: "ana@tiendasur.test" }),
      ),
      http.post("*/api/auth/resend-confirmation", async ({ request }) => {
        const body = (await request.json()) as { email: string };
        resentTo = body.email;
        return HttpResponse.json({ ok: true });
      }),
    );

    renderRegistro();
    fillAndSubmit();

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Te mandamos un correo a ana@tiendasur.test. Abrilo para activar tu cuenta",
    );
    expect(push).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Reenviar correo" }));
    await waitFor(() => expect(resentTo).toBe("ana@tiendasur.test"));
    expect(await screen.findByText(/Te volvimos a mandar el correo/)).toBeInTheDocument();

    server.use(
      http.post("*/api/auth/resend-confirmation", () =>
        HttpResponse.json({ code: "too_many_requests" }, { status: 429 }),
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: "Reenviar correo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Se pidió demasiadas veces");
    expect(screen.queryByText(/Te volvimos a mandar el correo/)).toBeNull();
  });

  it("redirige a la cuenta cuando el backend devuelve sesión (instalación dedicada)", async () => {
    server.use(
      http.post("*/api/auth/signup", () =>
        HttpResponse.json({ ok: true, accountId: 9 }),
      ),
    );

    renderRegistro();
    fillAndSubmit();

    await waitFor(() => expect(push).toHaveBeenCalledWith("/accounts/9"));
    expect(refresh).toHaveBeenCalled();
  });

  it("muestra el message del backend ante un 422 y el aviso de límite ante un 429", async () => {
    server.use(
      http.post("*/api/auth/signup", () =>
        HttpResponse.json(
          { message: "El email ya está registrado." },
          { status: 422 },
        ),
      ),
    );

    renderRegistro();
    fillAndSubmit();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "El email ya está registrado.",
    );

    server.use(
      http.post("*/api/auth/signup", () =>
        HttpResponse.json({}, { status: 429 }),
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Demasiados registros seguidos. Probá más tarde.",
      ),
    );
  });

  it("no crea la cuenta si las dos contraseñas no coinciden", async () => {
    const asked = vi.fn();
    server.use(http.post("*/api/auth/signup", () => (asked(), HttpResponse.json({}))));
    renderRegistro();
    fillAndSubmit("secreto124");
    expect(await screen.findByText("Las contraseñas no coinciden")).toBeInTheDocument();
    expect(asked).not.toHaveBeenCalled();
  });

  it("muestra el plan elegido en la landing y lo manda con el registro", async () => {
    const sent: Array<Record<string, unknown>> = [];
    server.use(
      http.get("*/api/v1/billing/plans/public", () =>
        HttpResponse.json({
          plans: [{ slug: "pro", name: "Pro", price_usd_cents: 6000, trial_days: 30 }],
        }),
      ),
      http.post("*/api/auth/signup", async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ email: "ana@tiendasur.test" });
      }),
      http.post("*/api/auth/resend-confirmation", async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ ok: true });
      }),
    );
    window.history.replaceState(null, "", "/registro?plan=pro");
    renderRegistro();
    expect(await screen.findByText(/USD 60 por mes/)).toHaveTextContent("30 días de prueba gratis");
    fillAndSubmit();
    fireEvent.click(await screen.findByRole("button", { name: "Reenviar correo" }));
    await waitFor(() => expect(sent.map((s) => s.plan)).toEqual(["pro", "pro"]));
    expect(sent[0]).not.toHaveProperty("passwordConfirmation");
  });

  it("avisa cuando el registro está cerrado en la instalación", async () => {
    server.use(
      http.get("*/api/v1/installation/public", () =>
        HttpResponse.json({ signup_enabled: false, multitenant: true }),
      ),
    );

    renderRegistro();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "El registro no está abierto en esta instalación",
    );
    expect(
      screen.getByRole("link", { name: /iniciar sesión/i }),
    ).toHaveAttribute("href", "/login");
  });
});
