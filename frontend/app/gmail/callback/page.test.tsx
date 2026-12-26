import { render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import GmailCallbackPage from "./page";

const replace = vi.fn();
const router = { replace };
let query = "";
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  useSearchParams: () => new URLSearchParams(query),
}));

// What the backend signs into the link to Google.
const STATE = `${btoa(JSON.stringify({ account_id: 7, flow: "gmail_mcp:3:read" }))}.firma`;

let posted: unknown[] = [];
const server = setupServer(
  http.post("*/accounts/7/gmail_mcp", async ({ request }) => {
    posted.push(await request.json());
    return HttpResponse.json({ connected: true });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => {
  server.resetHandlers();
  posted = [];
  replace.mockReset();
});
afterAll(() => server.close());

describe("the way back from Google", () => {
  it("connects the account of the link once and returns to Integrations", async () => {
    query = new URLSearchParams({ code: "4/abc", state: STATE }).toString();
    render(
      <StrictMode>
        <GmailCallbackPage />
      </StrictMode>,
    );
    await waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/accounts/7/settings/integrations"),
    );
    expect(posted).toEqual([{ code: "4/abc", state: STATE }]);
  });

  it("says why it couldn't, with the way back", async () => {
    server.use(
      http.post("*/accounts/7/gmail_mcp", () =>
        HttpResponse.json({ message: "scope", code: "gmail_mcp.scope" }, { status: 422 }),
      ),
    );
    query = new URLSearchParams({ code: "4/abc", state: STATE }).toString();
    render(<GmailCallbackPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("quedó sin marcar el permiso");
    expect(screen.getByRole("link", { name: "Volver a AloStudio" })).toHaveAttribute(
      "href",
      "/accounts/7/settings/integrations",
    );
    expect(replace).not.toHaveBeenCalled();
  });

  it("doesn't call anybody when they cancelled in Google", async () => {
    query = new URLSearchParams({ error: "access_denied", state: STATE }).toString();
    render(<GmailCallbackPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Se canceló la conexión");
    expect(posted).toEqual([]);
  });
});
