import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import type { InboxDetail, InboxUpdateInput } from "@/lib/api/inboxes";

import { WebChatPanel } from "./web-chat-panel";

const SCRIPT = '<script src="https://alostudio.test/widget/tok/chat.js" async></script>';

const INBOX = {
  id: 4,
  channel_id: 2,
  name: "Web",
  channel_type: "Channel::WebWidget",
  greeting_enabled: true,
  greeting_message: "¡Hola! Soy Rosa.",
  working_hours_enabled: true,
  out_of_office_message: null,
  website_token: "tok",
  web_widget_script: SCRIPT,
  widget_color: "#7a1f4b",
  welcome_title: null,
  welcome_tagline: null,
  allowed_domains: "rosa.uy,tienda.rosa.uy",
  selected_feature_flags: ["attachments", "emoji_picker", "end_conversation"],
  pre_chat_form_enabled: false,
  pre_chat_form_options: {
    pre_chat_fields: [{ name: "emailAddress", enabled: true, required: true }],
  },
  appearance: { position: "right", launcher_text: "", locale: "auto", theme: "light" },
} as unknown as InboxDetail;

let patched: InboxUpdateInput | null = null;

const server = setupServer(
  http.get("*/api/v1/profile", () =>
    HttpResponse.json({ data: { id: 1, accounts: [{ id: 1, name: "Florería Rosa" }] } }),
  ),
  http.patch("*/inboxes/4", async ({ request }) => {
    patched = (await request.json()) as InboxUpdateInput;
    const { channel, ...rest } = patched;
    return HttpResponse.json({ ...INBOX, ...rest, ...channel, allowed_domains: "rosa.uy" });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  patched = null;
  Element.prototype.scrollTo = vi.fn() as never; // Not in jsdom.
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function show(over: Partial<InboxDetail> = {}) {
  return render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <WebChatPanel accountId="1" inbox={{ ...INBOX, ...over }} />
    </QueryClientProvider>,
  );
}

const save = () => screen.getByRole("button", { name: "Guardar" });
const pick = (group: string, option: string) =>
  fireEvent.click(
    within(screen.getByRole("group", { name: group })).getByRole("button", { name: option }),
  );
/** The visitor's window, as they would see it. */
const preview = async (title = "Florería Rosa") =>
  within(await screen.findByLabelText(title, { selector: "section" }));

describe("WebChatPanel", () => {
  it("gives the line to paste, and where to try the chat", async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    show();
    expect(screen.getByText(SCRIPT)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Copiar" }));
    expect(await screen.findByRole("button", { name: "Copiado" })).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith(SCRIPT);
    expect(screen.getByRole("link", { name: "Probar el chat" })).toHaveAttribute(
      "href",
      "/widget/tok",
    );
    vi.unstubAllGlobals();
  });

  it("saves everything where the server expects it", async () => {
    show();
    expect(save()).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Título"), { target: { value: " Rosa " } });
    fireEvent.change(screen.getByLabelText("Saludo"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Color", { selector: "[type=text]" }), {
      target: { value: "2563EB" },
    });
    pick("Fondo", "Oscuro");
    pick("Lado de la pantalla", "Izquierda");
    fireEvent.change(screen.getByLabelText("Texto del botón"), { target: { value: "Ayuda" } });
    fireEvent.change(screen.getByLabelText("Idioma"), { target: { value: "pt" } });
    pick("Nombre", "Obligatorio");
    pick("Teléfono", "Opcional");
    fireEvent.click(screen.getByLabelText("Terminar el chat"));
    fireEvent.change(screen.getByLabelText("Mensaje fuera de horario"), {
      target: { value: "Volvemos a las 9." },
    });
    fireEvent.change(screen.getByLabelText("Webs permitidas"), {
      target: { value: "rosa.uy\nhttps://www.rosa.uy/ramos" },
    });
    fireEvent.click(save());

    expect(await screen.findByRole("status")).toHaveTextContent("Guardado");
    expect(patched).toEqual({
      greeting_enabled: false,
      greeting_message: "",
      out_of_office_message: "Volvemos a las 9.",
      channel: {
        welcome_title: "Rosa",
        welcome_tagline: "",
        widget_color: "#2563EB",
        allowed_domains: "rosa.uy\nhttps://www.rosa.uy/ramos",
        // The flags that aren't on this screen stay as they were.
        selected_feature_flags: ["attachments", "emoji_picker"],
        pre_chat_form_enabled: true,
        pre_chat_form_options: {
          pre_chat_fields: [
            { name: "fullName", enabled: true, required: true },
            { name: "emailAddress", enabled: false, required: false },
            { name: "phoneNumber", enabled: true, required: false },
          ],
        },
        appearance: { position: "left", launcher_text: "Ayuda", locale: "pt", theme: "dark" },
      },
    });
    // As the server left it, and nothing else to save.
    expect(screen.getByLabelText("Webs permitidas")).toHaveValue("rosa.uy");
    expect(save()).toBeDisabled();
  });

  it("names the website that isn't one", async () => {
    server.use(
      http.patch("*/inboxes/4", () =>
        HttpResponse.json(
          { message: "allowed_domains is invalid", code: "invalid_domain", domain: "rosa" },
          { status: 422 },
        ),
      ),
    );
    show();
    fireEvent.change(screen.getByLabelText("Webs permitidas"), { target: { value: "rosa" } });
    fireEvent.click(save());
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "«rosa» no es la dirección de una web.",
    );
    expect(screen.getByLabelText("Webs permitidas")).toHaveValue("rosa");
  });

  it("doesn't save half a color, and warns about the pale ones", () => {
    show();
    const color = screen.getByLabelText("Color", { selector: "[type=text]" });
    fireEvent.change(color, { target: { value: "#7a1" } });
    expect(save()).toBeDisabled();
    expect(screen.getByText(/Escribilo así/)).toBeInTheDocument();
    fireEvent.change(color, { target: { value: "#1f93ff" } });
    expect(save()).toBeEnabled();
    expect(screen.getByText(/El texto cuesta leerse/)).toBeInTheDocument();
  });

  it("shows the visitor's own window while choosing", async () => {
    show();
    const chat = await preview(); // Without a title, the account's name.
    expect(chat.getByText("¡Hola! Soy Rosa.")).toBeInTheDocument();
    pick("Correo", "Obligatorio");
    expect(chat.getByText("Antes de empezar")).toBeInTheDocument();

    pick("Cómo se ve", "Conversando");
    expect(chat.getByText("Hola, ¿hacen envíos?")).toBeInTheDocument();
    pick("Cómo se ve", "Fuera de horario");
    fireEvent.change(screen.getByLabelText("Mensaje fuera de horario"), {
      target: { value: "Volvemos a las 9." },
    });
    expect(chat.getByText("Volvemos a las 9.", { selector: "p" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Idioma"), { target: { value: "en" } });
    await waitFor(() => expect(chat.getByText("Before we start")).toBeInTheDocument());
  });

  it("lets the visitors talk to the AI and picks its voice", async () => {
    let saved: unknown = null;
    const voice = {
      enabled: false,
      ai_voice: "Kore",
      ai_voices: ["Kore", "Puck"],
      ai_available: true,
      ai_answers: true,
      visitor_seconds: 180,
      daily_minutes: null,
    };
    server.use(
      http.get("*/calls/web_settings/4", () => HttpResponse.json(voice)),
      http.put("*/calls/web_settings/4", async ({ request }) => {
        saved = await request.json();
        return HttpResponse.json({ ...voice, ...(saved as object) });
      }),
    );
    show();
    fireEvent.click(await screen.findByRole("checkbox", { name: /Dejar que hablen por voz/ }));
    await waitFor(() => expect(saved).toEqual({ enabled: true }));
    fireEvent.change(await screen.findByLabelText("Voz"), { target: { value: "Puck" } });
    await waitFor(() => expect(saved).toEqual({ enabled: true, ai_voice: "Puck" }));
    const day = await screen.findByLabelText("Minutos por día entre todos los visitantes");
    await waitFor(() => expect(day).toBeEnabled());
    fireEvent.change(day, { target: { value: "30" } });
    fireEvent.blur(day);
    await waitFor(() => expect(saved).toEqual({ enabled: true, daily_minutes: 30 }));
  });
});
