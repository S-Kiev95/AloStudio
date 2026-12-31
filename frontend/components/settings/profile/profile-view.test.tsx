import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { ProfileView } from "./profile-view";

// The language card switches through the router, and a new photo changes the
// button of the top bar.
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh, push: vi.fn(), replace: vi.fn() }),
}));

const PHOTO = "/api/backend/api/v1/users/1/avatar?v=abc";
let putBody: unknown = null;
let currentAvatar: string | null = null;

function profilePayload() {
  return {
    data: {
      id: 1,
      name: "Me",
      email: "me@example.com",
      account_id: 7,
      accounts: [{ id: 7, name: "WS" }],
      avatar_url: currentAvatar,
      custom_attributes: {},
    },
  };
}

const server = setupServer(
  http.get("*/api/v1/profile", () => HttpResponse.json(profilePayload())),
  http.post("*/api/v1/profile/avatar", () => {
    currentAvatar = PHOTO;
    return HttpResponse.json(profilePayload());
  }),
  http.put("*/api/v1/profile", async ({ request }) => {
    putBody = await request.json();
    const b = putBody as { profile?: { avatar_url?: string } };
    if (b.profile && "avatar_url" in b.profile) {
      currentAvatar = b.profile.avatar_url || null;
    }
    return HttpResponse.json(profilePayload());
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  putBody = null;
  currentAvatar = null;
  refresh.mockClear();
});
afterAll(() => server.close());

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("ProfileView avatar", () => {
  const file = new File(["x"], "me.png", { type: "image/png" });
  const pick = (picked = file) =>
    fireEvent.change(screen.getByLabelText("Subir foto de perfil"), {
      target: { files: [picked] },
    });

  it("uploads a picked image, shows it and removes it", async () => {
    wrap(<ProfileView />);
    // Form hydrated once the profile loads.
    await screen.findByDisplayValue("Me");
    const sent = vi.spyOn(globalThis, "fetch");

    pick();

    // The link the API gives, never where the file is kept.
    const img = await screen.findByAltText("Foto de perfil");
    expect(img).toHaveAttribute("src", PHOTO);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    // A form with the file, whose type is for the browser to say.
    const [, request] = sent.mock.calls.find(([url]) => String(url).endsWith("/avatar"))!;
    expect((request!.body as FormData).get("file")).toHaveProperty("name", "me.png");
    expect(request!.headers).not.toHaveProperty("Content-Type");
    sent.mockRestore();

    fireEvent.click(await screen.findByRole("button", { name: "Quitar" }));
    await waitFor(() => expect(screen.queryByAltText("Foto de perfil")).toBeNull());
    expect(putBody).toEqual({ profile: { avatar_url: "" } });
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("says so when the file can't be read", async () => {
    server.use(
      http.post("*/api/v1/profile/avatar", () =>
        HttpResponse.json({ code: "picture_unreadable" }, { status: 422 }),
      ),
    );
    wrap(<ProfileView />);
    await screen.findByDisplayValue("Me");

    pick();

    expect(await screen.findByRole("alert")).toHaveTextContent("No pudimos leer la foto");
    expect(screen.queryByAltText("Foto de perfil")).toBeNull();

    // One that is too big is not even sent.
    const huge = new File(["x"], "me.png", { type: "image/png" });
    Object.defineProperty(huge, "size", { value: 31 * 1024 * 1024 });
    pick(huge);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("30 MB"));
  });
});

describe("ProfileView language", () => {
  it("switches at once and saves the choice keeping other ui_settings", async () => {
    server.use(
      http.get("*/api/v1/profile", () =>
        HttpResponse.json({
          data: { ...profilePayload().data, ui_settings: { theme: "dark" } },
        }),
      ),
    );
    wrap(<ProfileView />);
    await screen.findByDisplayValue("Me");

    const combobox = screen.getByRole("combobox", {
      name: "Idioma de la interfaz",
    });
    fireEvent.click(combobox);
    fireEvent.click(screen.getByRole("option", { name: "Português" }));

    expect(document.cookie).toContain("alo_locale=pt");
    expect(refresh).toHaveBeenCalled();
    await waitFor(() =>
      expect(putBody).toEqual({
        profile: { ui_settings: { theme: "dark", locale: "pt" } },
      }),
    );
  });
});
