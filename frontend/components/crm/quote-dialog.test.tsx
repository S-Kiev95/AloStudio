import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { Quote } from "@/lib/api/crm";
import { createTranslate } from "@/lib/i18n/translate";

import { QuoteDialog } from "./quote-dialog";
import { quoteText } from "./quote-print";

let sent: Record<string, unknown> | null = null;
const calls: string[] = [];
const server = setupServer(
  http.get("*/products*", () =>
    HttpResponse.json([
      { id: 7, name: "Curso de Excel", price: 1200, currency: "UYU", enabled: true },
    ]),
  ),
  http.patch("*/crm/quotes/4", () => {
    calls.push("patch");
    return HttpResponse.json({ id: 4 });
  }),
  http.post("*/crm/quotes/4/send", async ({ request }) => {
    calls.push("send");
    sent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ message_id: 1 });
  }),
  http.post("*/crm/quotes", async ({ request }) => {
    sent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ id: 1 });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  sent = null;
  calls.length = 0;
});
afterAll(() => server.close());

function renderDialog() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <QuoteDialog
        accountId="1"
        open
        onClose={() => {}}
        opportunity={{ id: 9, title: "Excel para Lucía", contact: { id: 5, name: "Lucía" } }}
      />
    </QueryClientProvider>,
  );
}

describe("QuoteDialog", () => {
  it("suma las líneas con descuento e IVA y manda el presupuesto de la oportunidad", async () => {
    renderDialog();
    const dialog = screen.getByRole("dialog", { hidden: true });
    // The opportunity's title is the starting title.
    expect(within(dialog).getByLabelText(/Título/)).toHaveValue("Excel para Lucía");

    // A catalogue product fills the description and the price.
    await within(dialog).findByRole("option", { name: "Curso de Excel", hidden: true });
    fireEvent.change(within(dialog).getByLabelText("Producto"), { target: { value: "7" } });
    expect(within(dialog).getByLabelText("Descripción")).toHaveValue("Curso de Excel");
    fireEvent.change(within(dialog).getByLabelText("Cant."), { target: { value: "2" } });
    fireEvent.change(within(dialog).getByLabelText("Desc. %"), { target: { value: "10" } });

    fireEvent.click(within(dialog).getByRole("button", { name: /Agregar línea/, hidden: true }));
    const descriptions = within(dialog).getAllByLabelText("Descripción");
    fireEvent.change(descriptions[1], { target: { value: "Material" } });
    fireEvent.change(within(dialog).getAllByLabelText("Precio")[1], {
      target: { value: "150,50" },
    });
    fireEvent.change(within(dialog).getByLabelText("IVA (%)"), { target: { value: "22" } });

    // 2 × 1200 − 10 % = 2160; + 150,50 = 2310,50; + 22 % = 2818,81.
    expect(screen.getByTestId("quote-total").textContent).toMatch(/2\.818,81/);

    fireEvent.click(within(dialog).getByRole("button", { name: /Crear presupuesto/, hidden: true }));
    await new Promise((r) => setTimeout(r, 50));
    expect(sent).toMatchObject({
      title: "Excel para Lucía",
      opportunity_id: 9,
      contact_id: 5,
      currency: "UYU",
      tax_percent: 22,
      items: [
        { product_id: 7, description: "Curso de Excel", quantity: 2, unit_price: 1200, discount_percent: 10 },
        { product_id: null, description: "Material", quantity: 1, unit_price: 150.5, discount_percent: 0 },
      ],
    });
  });

  it("no guarda líneas a medias", async () => {
    renderDialog();
    const dialog = screen.getByRole("dialog", { hidden: true });
    fireEvent.change(within(dialog).getByLabelText("Descripción"), { target: { value: "Algo" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /Crear presupuesto/, hidden: true }));
    expect(await within(dialog).findByRole("alert", { hidden: true })).toHaveTextContent(
      /Revisá las líneas/,
    );
    expect(sent).toBeNull();
  });
});

describe("quoteText", () => {
  it("arma el texto para pegar en un chat", () => {
    const t = createTranslate("es");
    const quote = {
      number: 3,
      title: "Excel",
      currency: "UYU",
      tax_percent: 22,
      valid_until: null,
      notes: "Pago contado.",
      items: [
        { product_id: null, description: "Curso", quantity: 2, unit_price: 100, discount_percent: 0, total: 200 },
      ],
      subtotal: 200,
      tax: 44,
      total: 244,
    } as unknown as Quote;
    const text = quoteText(quote, t, "es-UY");
    expect(text).toContain("Presupuesto N.º 3: Excel");
    expect(text).toMatch(/• Curso: 2 × .*100.* = .*200/);
    expect(text).toMatch(/IVA \(22 %\): .*44/);
    expect(text).toMatch(/Total: .*244/);
    expect(text).toContain("Pago contado.");
  });
});

describe("mandar el presupuesto por el chat", () => {
  it("guarda lo que está en pantalla y lo manda como PDF a su conversación", async () => {
    const quote = {
      id: 4,
      number: 4,
      title: "Excel",
      status: "draft",
      status_changed_at: null,
      contact_id: 5,
      contact: { id: 5, name: "Lucía", email: null },
      opportunity_id: null,
      opportunity: null,
      conversation_display_id: 42,
      currency: "UYU",
      tax_percent: 0,
      valid_until: null,
      notes: null,
      items: [
        { product_id: null, description: "Curso", quantity: 1, unit_price: 100, discount_percent: 0, total: 100 },
      ],
      subtotal: 100,
      tax: 0,
      total: 100,
      created_at: null,
      updated_at: null,
    } as Quote;
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <QuoteDialog accountId="1" open onClose={() => {}} initial={quote} />
      </QueryClientProvider>,
    );
    const dialog = screen.getByRole("dialog", { hidden: true });
    fireEvent.click(within(dialog).getByRole("button", { name: /Mandar por el chat/, hidden: true }));
    await waitFor(() => expect(calls).toEqual(["patch", "send"]));
    expect(sent).toEqual({ conversation_display_id: 42, locale: "es" });
  });
});
