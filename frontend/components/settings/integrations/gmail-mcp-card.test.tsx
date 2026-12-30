import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { GmailMcpCard } from "./gmail-mcp-card";

const GOOGLE = "https://accounts.google.com/o/oauth2/v2/auth?x=1";
const NEW = { available: true, connected: false, email: null, access: null, problem: null };
const CONNECTED = { ...NEW, connected: true, email: "info@instituto.example.com", access: "read" };

let status: Record<string, unknown> = {};
let asked: string | null = null;
let deleted = false;

const server = setupServer(
  http.get("*/accounts/1/gmail_mcp", () => HttpResponse.json(status)),
  http.get("*/accounts/1/gmail_mcp/authorize_url", ({ request }) => {
    asked = new URL(request.url).searchParams.get("access");
    return HttpResponse.json({ url: GOOGLE });
  }),
  http.delete("*/accounts/1/gmail_mcp", () => {
    deleted = true;
    return HttpResponse.json(NEW);
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  asked = null;
  deleted = false;
  vi.restoreAllMocks();
});
afterAll(() => server.close());

function renderCard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <GmailMcpCard accountId="1" />
    </QueryClientProvider>,
  );
}

function watchLeaving() {
  const assign = vi.fn();
  vi.spyOn(window, "location", "get").mockReturnValue({
    ...window.location,
    assign,
  } as unknown as Location);
  return assign;
}

describe("GmailMcpCard", () => {
  it("is hidden while the account can't have it", async () => {
    status = { ...NEW, available: false };
    renderCard();
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByText("Gmail para el Agente")).not.toBeInTheDocument();
  });

  it("says what happens with the mail and asks Google for no more than what was picked", async () => {
    status = NEW;
    const assign = watchLeaving();
    renderCard();
    expect(await screen.findByText(/se le manda a OpenAI/)).toBeInTheDocument();
    expect(screen.getByText(/también los operadores, puede ver cualquier correo/)).toBeInTheDocument();
    expect(screen.getByText(/marcá la casilla del permiso de Gmail/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /^Buscar y leer/ })).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Aceptar y conectar Gmail" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith(GOOGLE));
    expect(asked).toBe("read");
  });

  it("asks for writing when that is what they want", async () => {
    status = NEW;
    const assign = watchLeaving();
    renderCard();
    fireEvent.click(await screen.findByRole("radio", { name: /^Buscar, leer y escribir/ }));
    fireEvent.click(screen.getByRole("button", { name: "Aceptar y conectar Gmail" }));
    await waitFor(() => expect(assign).toHaveBeenCalled());
    expect(asked).toBe("write");
  });

  it("connected, offers Google again only to change what it can do", async () => {
    status = CONNECTED;
    renderCard();
    expect(await screen.findByText("Conectado a info@instituto.example.com")).toBeInTheDocument();
    const again = "Aceptar y conectar de nuevo";
    expect(screen.queryByRole("button", { name: again })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /^Buscar, leer y escribir/ }));
    expect(screen.getByRole("button", { name: again })).toBeInTheDocument();
    expect(screen.getByText(/se le manda a OpenAI/)).toBeInTheDocument();
  });

  it("disconnects after saying that its chats go too", async () => {
    status = CONNECTED;
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderCard();
    const leave = await screen.findByRole("button", { name: "Desconectar" });
    fireEvent.click(leave);
    await waitFor(() => expect(confirm).toHaveBeenCalled());
    expect(confirm.mock.calls[0]?.[0]).toContain("se borran los chats");
    expect(deleted).toBe(false);

    confirm.mockReturnValue(true);
    fireEvent.click(leave);
    expect(
      await screen.findByRole("button", { name: "Aceptar y conectar Gmail" }),
    ).toBeInTheDocument();
    expect(deleted).toBe(true);
  });

  it("says when Google stopped accepting it, and lets them connect again", async () => {
    status = { ...CONNECTED, problem: "revoked" };
    renderCard();
    expect(await screen.findByRole("alert")).toHaveTextContent("Google ya no acepta");
    expect(screen.getByRole("button", { name: "Aceptar y conectar de nuevo" })).toBeInTheDocument();
  });

  it("without the plan any more, only lets them disconnect", async () => {
    status = { ...CONNECTED, available: false };
    renderCard();
    expect(await screen.findByRole("alert")).toHaveTextContent("ya no tiene esta función");
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Desconectar" })).toBeInTheDocument();
  });

  it("explains why it couldn't go to Google", async () => {
    status = NEW;
    server.use(
      http.get("*/accounts/1/gmail_mcp/authorize_url", () =>
        HttpResponse.json({ message: "x", code: "gmail_mcp.unavailable" }, { status: 422 }),
      ),
    );
    renderCard();
    fireEvent.click(await screen.findByRole("button", { name: "Aceptar y conectar Gmail" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Esta instalación no tiene configurado Gmail para el Agente.",
    );
  });
});
