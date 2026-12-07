import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import type { PermissionTemplate } from "@/lib/api/calls";

import { PermissionTemplateSection } from "./permission-template-section";

let sent: { text?: string } | null = null;
const server = setupServer(
  http.post("*/calls/settings/3/permission_template", async ({ request }) => {
    sent = (await request.json()) as { text?: string };
    return HttpResponse.json({
      permission_template: { name: "permiso_llamada", language: "es", status: "PENDING" },
    });
  }),
);
beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  sent = null;
});
afterAll(() => server.close());

function renderIt(template: PermissionTemplate | null) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <PermissionTemplateSection accountId="1" inboxId={3} template={template} />
    </QueryClientProvider>,
  );
}

describe("PermissionTemplateSection", () => {
  it("sin plantilla, la crea con el texto propuesto", async () => {
    renderIt(null);
    expect(screen.getByText("Este número todavía no tiene la plantilla.")).toBeInTheDocument();
    expect(screen.getByLabelText("Texto de la plantilla")).toHaveValue(
      "Te escribimos por tu consulta. ¿Te podemos llamar por WhatsApp para ayudarte?",
    );
    fireEvent.click(screen.getByRole("button", { name: "Crear la plantilla" }));
    await waitFor(() => expect(sent?.text).toMatch(/^Te escribimos/));
  });

  it("dice si Meta la aprobó o la rechazó", () => {
    const { unmount } = renderIt({ name: "permiso_llamada", language: "es", status: "APPROVED" });
    expect(screen.getByRole("status")).toHaveTextContent(/aprobada/);
    expect(screen.queryByRole("button")).toBeNull();
    unmount();
    renderIt({ name: "permiso_llamada", language: "es", status: "REJECTED" });
    expect(screen.getByRole("status")).toHaveTextContent(/rechazó/);
  });
});
