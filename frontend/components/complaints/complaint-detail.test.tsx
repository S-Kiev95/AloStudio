import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type { Complaint } from "@/lib/api/complaints";

import { ComplaintDetail } from "./complaint-detail";
import { complaint } from "./test-complaint";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

let current: Complaint = complaint;
let patches: unknown[] = [];
let assessed = 0;

const server = setupServer(
  http.get("*/complaints/7", () => HttpResponse.json(current)),
  http.patch("*/complaints/7", async ({ request }) => {
    const body = (await request.json()) as Partial<Complaint>;
    patches.push(body);
    current = { ...current, ...body, reviewed_by: "Sofía", reviewed_at: "2026-12-20T16:00:00Z" };
    return HttpResponse.json(current);
  }),
  http.post("*/complaints/7/assess", () => {
    assessed += 1;
    current = { ...current, assessment: "unclear", assessment_reason: "Falta la fecha del curso." };
    return HttpResponse.json(current);
  }),
  http.get("*/profile", () =>
    HttpResponse.json({
      data: { id: 1, name: "Sofía", email: "s@a.com", accounts: [{ id: 1, name: "X", role: 0 }] },
    }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  current = complaint;
  patches = [];
  assessed = 0;
});
afterAll(() => server.close());

function renderView() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ComplaintDetail accountId="1" complaintId={7} />
    </QueryClientProvider>,
  );
}

describe("ComplaintDetail", () => {
  it("shows who they said they are against their card, what happened and the AI's view", async () => {
    renderView();

    expect(await screen.findByText("R-0001 · No me llegó el certificado")).toBeInTheDocument();
    expect(screen.getByText("Cédula que dio")).toBeInTheDocument();
    expect(screen.getByText("4.123.456-7")).toBeInTheDocument();
    expect(screen.getAllByText("coincide con la ficha")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Ver ficha" })).toHaveAttribute("href", "/accounts/1/contacts/3");
    expect(screen.getByRole("link", { name: /Ver la conversación/ })).toHaveAttribute(
      "href",
      "/accounts/1/conversations/12",
    );
    expect(screen.getByText("Que me lo manden.")).toBeInTheDocument();
    expect(screen.getByText("El reglamento dice que el certificado llega en 30 días.")).toBeInTheDocument();
    // An operator can't delete it.
    expect(screen.queryByRole("button", { name: /Borrar|Eliminar/ })).not.toBeInTheDocument();
  });

  it("warns when nobody proved who wrote", async () => {
    current = { ...complaint, identity: "unknown", identity_detail: { name: "unknown", id: "unknown", unproved: true } };
    renderView();
    expect(await screen.findByText(/no se comparó con ninguna ficha/)).toBeInTheDocument();
    expect(screen.queryByText("coincide con la ficha")).not.toBeInTheDocument();
  });

  it("a person verifies the identity, sets the status and writes notes", async () => {
    renderView();
    await screen.findByText("R-0001 · No me llegó el certificado");

    fireEvent.click(screen.getByRole("button", { name: "Sí" }));
    expect(await screen.findByText(/Revisado por Sofía/)).toBeInTheDocument();
    expect(patches[0]).toEqual({ identity_verified: true });

    fireEvent.change(screen.getByRole("combobox", { name: "Estado" }), { target: { value: "resolved" } });
    fireEvent.change(screen.getByPlaceholderText("Qué se hizo, qué se le dijo al cliente…"), {
      target: { value: "Se reenvió el certificado." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Guardado.")).toBeInTheDocument();
    expect(patches[1]).toEqual({ status: "resolved", notes: "Se reenvió el certificado." });
  });

  it("asks the AI's view again", async () => {
    renderView();
    fireEvent.click(await screen.findByRole("button", { name: /Volver a evaluar/ }));
    expect(await screen.findByText("Falta la fecha del curso.")).toBeInTheDocument();
    expect(assessed).toBe(1);
  });
});
