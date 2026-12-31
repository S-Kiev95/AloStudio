import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
} from "vitest";

import { ConfirmDialogProvider } from "@/components/ui/confirm-dialog";

import { AgentsView } from "./agents-view";

const agents = [
  {
    id: 10,
    account_id: 1,
    name: "Ada Lovelace",
    email: "ada@example.com",
    role: 1, // administrator
    confirmed: true,
    available_name: "Ada",
    thumbnail: "/api/backend/api/v1/users/10/avatar?v=abc",
    availability_status: "offline",
    auto_offline: true,
  },
  {
    id: 11,
    account_id: 1,
    name: "Bob Pending",
    email: "bob@example.com",
    role: 0, // agent
    confirmed: false,
    available_name: "Bob",
    thumbnail: "",
    availability_status: "offline",
    auto_offline: true,
  },
];

const server = setupServer(
  http.get("*/agents", () => HttpResponse.json(agents)),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("AgentsView", () => {
  it("lists agents with role + pending badge + email", async () => {
    renderWithQuery(<AgentsView accountId="1" />);
    expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument();
    expect(await screen.findByText("Bob Pending")).toBeInTheDocument();
    expect(screen.getByText("ada@example.com")).toBeInTheDocument();
    expect(screen.getByText("Pendiente")).toBeInTheDocument();
    // Each one's photo, or their initials.
    const [ada, bob] = screen.getAllByRole("listitem");
    expect(ada.querySelector("img")).toHaveAttribute("src", agents[0].thumbnail);
    expect(bob.querySelector("img")).toBeNull();
    expect(bob).toHaveTextContent("BP");
    // The role selects show the current role per row.
    const selects = screen.getAllByRole("combobox", { name: /rol/i });
    expect(selects).toHaveLength(2);
    expect((selects[0] as HTMLSelectElement).value).toBe("administrator");
    expect((selects[1] as HTMLSelectElement).value).toBe("agent");
    expect(screen.getAllByRole("option", { name: "Operador" }).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("button", { name: "Invitar operador" })).toBeInTheDocument();
  });

  it("pasados los usuarios del plan pregunta el precio y solo invita con el sí", async () => {
    const accepted: (boolean | undefined)[] = [];
    server.use(
      http.post("*/agents", async ({ request }) => {
        const { accept_extra_user } = (await request.json()) as { accept_extra_user?: boolean };
        accepted.push(accept_extra_user);
        return accept_extra_user
          ? HttpResponse.json({ ...agents[1], id: 12 })
          : HttpResponse.json(
              { message: "In English", code: "extra_user_price", included: 5, people: 7, extra_price: 10 },
              { status: 409 },
            );
      }),
    );
    renderWithQuery(
      <ConfirmDialogProvider>
        <AgentsView accountId="1" />
      </ConfirmDialogProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Invitar operador" }));
    fireEvent.change(screen.getByLabelText(/Nombre/), { target: { value: "Una más" } });
    fireEvent.change(screen.getByLabelText(/Email/), { target: { value: "una@example.com" } });
    const send = screen.getByRole("button", { name: "Enviar invitación" });

    fireEvent.click(send);
    const dialog = await screen.findByRole("alertdialog", { name: "Tu plan incluye 5 usuarios" });
    expect(dialog).toHaveTextContent(/van a ser 7: 2 extra, US.{1,3}20,00 por mes/);
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(accepted).toEqual([undefined]);

    fireEvent.click(send);
    fireEvent.click(await screen.findByRole("button", { name: "Aceptar e invitar" }));
    expect(await screen.findByText(/Le mandamos una invitación a/)).toBeVisible();
    expect(accepted).toEqual([undefined, undefined, true]);
  });
});
