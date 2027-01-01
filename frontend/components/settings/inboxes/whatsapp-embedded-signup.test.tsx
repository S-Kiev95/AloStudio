import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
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

import {
  META_PAYMENT_GUIDE_URL,
  META_PAYMENT_METHODS_URL,
  META_WHATSAPP_RATES_URL,
} from "@/lib/meta-billing";

import {
  type FBLoginResponse,
  WhatsappEmbeddedSignup,
} from "./whatsapp-embedded-signup";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
}));

const ENDPOINT = "*/api/v1/accounts/1/whatsapp/embedded_signup";
// Every test starts with the installation ready to connect.
const server = setupServer(
  http.get(ENDPOINT, () =>
    HttpResponse.json({
      ready: true,
      missing: [],
      app_id: "111",
      config_id: "cfg-1",
      graph_api_version: "v23.0",
    }),
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  push.mockClear();
  delete window.FB;
});
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function renderButton() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <WhatsappEmbeddedSignup accountId="1" />
    </QueryClientProvider>,
  );
}

/** What Meta's window posts to the panel. */
function metaSays(
  event: string,
  data: object,
  origin = "https://www.facebook.com",
) {
  act(() => {
    window.dispatchEvent(
      new MessageEvent("message", {
        origin,
        data: JSON.stringify({ type: "WA_EMBEDDED_SIGNUP", event, data }),
      }),
    );
  });
}

const connectButton = () =>
  screen.getByRole("button", { name: "Conectar WhatsApp" });

async function clickConnect() {
  await waitFor(() => expect(connectButton()).toBeEnabled());
  fireEvent.click(connectButton());
  await screen.findByRole("button", { name: "Conectando…" });
}

/** Opens Meta's window. `answer` is what FB.login gives back when it closes:
 *  a code only if the client pressed its last button. */
async function openMetaWindow() {
  const posted: unknown[] = [];
  server.use(
    http.post(ENDPOINT, async ({ request }) => {
      posted.push(await request.json());
      return HttpResponse.json({ created: true, inbox: { id: 44 } });
    }),
  );
  let callback: ((res: FBLoginResponse) => void) | undefined;
  window.FB = {
    init: vi.fn(),
    login: vi.fn((cb: (res: FBLoginResponse) => void) => {
      callback = cb;
    }),
  };
  renderButton();
  await clickConnect();
  await waitFor(() => expect(callback).toBeDefined());
  const answer = (code?: string) =>
    act(() => callback!({ authResponse: code ? { code } : null }));
  return { answer, posted };
}

describe("WhatsappEmbeddedSignup", () => {
  it("deshabilita el botón y lista los ajustes faltantes cuando ready es false", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json({
          ready: false,
          missing: ["META_APP_ID", "WHATSAPP_EMBEDDED_SIGNUP_CONFIG_ID"],
          app_id: "",
          config_id: "",
          graph_api_version: "v23.0",
        }),
      ),
    );

    renderButton();

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Falta configurar en Ajustes → Instalación: META_APP_ID, WHATSAPP_EMBEDDED_SIGNUP_CONFIG_ID",
    );
    expect(
      screen.getByRole("button", { name: "Conectar WhatsApp" }),
    ).toBeDisabled();
  });

  it("dice antes de conectar quién paga los mensajes y dónde se carga el medio de pago", () => {
    renderButton();

    expect(
      screen.getByRole("heading", { name: "Los mensajes de WhatsApp se los pagás a Meta" }),
    ).toBeInTheDocument();
    for (const [name, href] of [
      ["Cargar el medio de pago en Meta", META_PAYMENT_METHODS_URL],
      ["Cómo cargarlo, paso a paso", META_PAYMENT_GUIDE_URL],
      ["Precios de Meta", META_WHATSAPP_RATES_URL],
    ] as const) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", href);
    }
  });

  it("inicia FB.login, combina el code con el evento WA_EMBEDDED_SIGNUP y abre la bandeja", async () => {
    let postedBody: unknown = null;
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json({
          ready: true,
          missing: [],
          app_id: "111",
          config_id: "cfg-1",
          graph_api_version: "v23.0",
        }),
      ),
      http.post(ENDPOINT, async ({ request }) => {
        postedBody = await request.json();
        return HttpResponse.json({
          created: true,
          inbox: {
            id: 42,
            channel_id: 9,
            name: "WhatsApp +59892111222",
            channel_type: "Channel::Whatsapp",
          },
        });
      }),
    );

    const init = vi.fn();
    let loginCallback: ((res: FBLoginResponse) => void) | null = null;
    const login = vi.fn((cb: (res: FBLoginResponse) => void) => {
      loginCallback = cb;
    });
    window.FB = { init, login };

    renderButton();

    const btn = await screen.findByRole("button", {
      name: "Conectar WhatsApp",
    });
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);

    await waitFor(() =>
      expect(init).toHaveBeenCalledWith({
        appId: "111",
        version: "v23.0",
        xfbml: false,
      }),
    );
    expect(login).toHaveBeenCalledWith(expect.any(Function), {
      config_id: "cfg-1",
      response_type: "code",
      override_default_response_type: true,
      extras: {
        setup: {},
        featureType: "whatsapp_business_app_onboarding",
        sessionInfoVersion: "3",
      },
    });

    // Mensaje de un origen ajeno se ignora.
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: "https://evil.example",
          data: JSON.stringify({
            type: "WA_EMBEDDED_SIGNUP",
            event: "FINISH",
            data: { phone_number_id: "pn-bad", waba_id: "waba-bad" },
          }),
        }),
      );
    });

    // Mensaje legítimo de Meta con los ids elegidos.
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: "https://www.facebook.com",
          data: JSON.stringify({
            type: "WA_EMBEDDED_SIGNUP",
            event: "FINISH",
            data: { phone_number_id: "pn-1", waba_id: "waba-1" },
          }),
        }),
      );
      loginCallback?.({ authResponse: { code: "code-1" } });
    });

    await waitFor(() =>
      expect(postedBody).toEqual({
        code: "code-1",
        waba_id: "waba-1",
        phone_number_id: "pn-1",
      }),
    );
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/accounts/1/settings/inboxes/42"),
    );
  });

  it("dice que se canceló, sin el nombre interno del paso, y muestra el error del POST", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json({
          ready: true,
          missing: [],
          app_id: "111",
          config_id: "cfg-1",
          graph_api_version: "v23.0",
        }),
      ),
      http.post(ENDPOINT, () =>
        HttpResponse.json(
          { message: "Ese número ya está conectado en otra cuenta." },
          { status: 422 },
        ),
      ),
    );

    window.FB = {
      init: vi.fn(),
      login: vi.fn((cb: (res: FBLoginResponse) => void) => {
        cb({ authResponse: { code: "code-err" } });
      }),
    };

    renderButton();

    const btn = await screen.findByRole("button", {
      name: "Conectar WhatsApp",
    });
    await waitFor(() => expect(btn).not.toBeDisabled());

    // Cancelación en el popup de Meta.
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: "https://web.facebook.com",
          data: JSON.stringify({
            type: "WA_EMBEDDED_SIGNUP",
            event: "CANCEL",
            data: { current_step: "VERIFY_NUMBER" },
          }),
        }),
      );
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /^Cancelaste la conexión\.$/,
    );

    // Flujo completo donde el POST falla con 422.
    fireEvent.click(btn);
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: "https://www.facebook.com",
          data: JSON.stringify({
            type: "WA_EMBEDDED_SIGNUP",
            event: "FINISH_ONLY_WABA",
            data: { phone_number_id: "pn-2", waba_id: "waba-2" },
          }),
        }),
      );
    });

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Ese número ya está conectado en otra cuenta.",
      ),
    );
    expect(push).not.toHaveBeenCalled();
  });

  it("conecta un número de la app WhatsApp Business con solo la WABA (coexistencia)", async () => {
    let postedBody: unknown = null;
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json({
          ready: true,
          missing: [],
          app_id: "111",
          config_id: "cfg-1",
          graph_api_version: "v23.0",
        }),
      ),
      http.post(ENDPOINT, async ({ request }) => {
        postedBody = await request.json();
        return HttpResponse.json({
          created: true,
          inbox: {
            id: 43,
            channel_id: 10,
            name: "Tienda Uno",
            channel_type: "Channel::Whatsapp",
          },
        });
      }),
    );
    window.FB = {
      init: vi.fn(),
      login: vi.fn((cb: (res: FBLoginResponse) => void) => {
        cb({ authResponse: { code: "code-coex" } });
      }),
    };

    renderButton();
    expect(
      await screen.findByText(/escaneás un QR con la app/),
    ).toBeInTheDocument();
    const btn = await screen.findByRole("button", {
      name: "Conectar WhatsApp",
    });
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);

    // A plain FINISH without the number is not enough.
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: "https://www.facebook.com",
          data: JSON.stringify({
            type: "WA_EMBEDDED_SIGNUP",
            event: "FINISH",
            data: { waba_id: "waba-x" },
          }),
        }),
      );
    });
    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          origin: "https://www.facebook.com",
          data: JSON.stringify({
            type: "WA_EMBEDDED_SIGNUP",
            event: "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING",
            data: { waba_id: "waba-3" },
          }),
        }),
      );
    });

    await waitFor(() =>
      expect(postedBody).toEqual({ code: "code-coex", waba_id: "waba-3" }),
    );
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/accounts/1/settings/inboxes/43"),
    );
  });

  // The X on Meta's last screen: the number arrives, the code never does.
  it.each([
    ["primero el aviso de Meta", true],
    ["primero la respuesta sin código", false],
  ])(
    "si se cierra con la X en la última pantalla, pide abrirla otra vez y terminar (%s)",
    async (_, noticeFirst) => {
      const { answer, posted } = await openMetaWindow();
      const finish = () =>
        metaSays("FINISH", { phone_number_id: "pn-1", waba_id: "waba-1" });

      if (noticeFirst) finish();
      else answer();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      if (noticeFirst) answer();
      else finish();

      expect(screen.getByRole("alert")).toHaveTextContent(
        "Falta un paso: abrí la ventana de Meta otra vez y, en la última pantalla, tocá «Finalizar» en vez de cerrarla.",
      );
      expect(posted).toEqual([]);

      // The second time, finished: the notice goes and the number connects.
      await clickConnect();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      finish();
      answer("code-2");
      await waitFor(() =>
        expect(push).toHaveBeenCalledWith("/accounts/1/settings/inboxes/44"),
      );
      expect(posted).toEqual([
        { code: "code-2", waba_id: "waba-1", phone_number_id: "pn-1" },
      ]);
    },
  );

  it.each([
    ["primero el aviso de Meta", true],
    ["primero la respuesta sin código", false],
  ])("si se cancela, sigue diciendo que se canceló (%s)", async (_, noticeFirst) => {
    const { answer } = await openMetaWindow();
    const cancel = () => metaSays("CANCEL", { current_step: "ASSET_SELECTION" });

    if (noticeFirst) cancel();
    else answer();
    if (noticeFirst) answer();
    else cancel();

    expect(screen.getByRole("alert")).toHaveTextContent(
      /^Cancelaste la conexión\.$/,
    );
    expect(connectButton()).toBeEnabled();
  });

  it.each([
    ["sin el número", { waba_id: "waba-1" }],
    ["sin la cuenta", { phone_number_id: "pn-1", messaging_account_ids: [] }],
    ["sin datos", {}],
  ])("un final %s lo dice en vez de quedar en «Conectando…»", async (_, data) => {
    const { answer, posted } = await openMetaWindow();

    metaSays("FINISH", data);
    answer("code-1");

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Meta no mandó los datos del número. Abrí su ventana otra vez, elegí el número y tocá «Finalizar» en la última pantalla.",
    );
    expect(connectButton()).toBeEnabled();
    expect(posted).toEqual([]);
  });

  // The end of version 5: https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/version-5
  it.each([
    ["FINISH", false],
    ["FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING", true],
  ])("entiende el final de la versión 5 de la ventana (%s)", async (event, onApp) => {
    const { answer, posted } = await openMetaWindow();

    metaSays(event, {
      phone_number_id: "pn-5",
      is_on_biz_app: onApp,
      messaging_account_ids: ["cuenta-1", "cuenta-2"],
      primary_waac_ids: [],
      business_id: "negocio-1",
    });
    answer("code-5");

    await waitFor(() =>
      expect(posted).toEqual([
        { code: "code-5", waba_id: "cuenta-1", phone_number_id: "pn-5" },
      ]),
    );
  });

  it.each([
    "https://facebook.com",
    "https://www.facebook.com",
    "https://web.facebook.com",
    "https://business.facebook.com",
    "https://a.b.facebook.com",
  ])("acepta el aviso de %s", (origin) => {
    renderButton();
    metaSays("CANCEL", {}, origin);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it.each([
    "https://facebook.com.ejemplo.test",
    "https://notfacebook.com",
    "http://www.facebook.com",
    "https://www-facebook.com",
    "https://wwwxfacebookxcom",
    "https://ejemplo.test/facebook.com",
    "null",
    "",
  ])("no acepta el aviso de %j", (origin) => {
    renderButton();
    metaSays("CANCEL", {}, origin);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("deja a mano lo que pide el soporte de Meta, aunque después se cierre la ventana", async () => {
    const { answer } = await openMetaWindow();

    metaSays("ERROR", {
      error_message: "Ese nombre no cumple las normas de WhatsApp.",
      error_code: 524126,
      session_id: "f34b51dab5e0498",
      timestamp: "1746041036000",
    });
    metaSays("CANCEL", { current_step: "ASSET_CREATION" });
    answer();

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Ese nombre no cumple las normas de WhatsApp.",
    );
    const details = screen.getByText(/error_code/);
    expect(details.textContent).toBe(
      "error_code: 524126\nsession_id: f34b51dab5e0498\ntimestamp: 1746041036000",
    );
    expect(
      screen.getByRole("button", {
        name: "Copiar Datos para el soporte de Meta",
      }),
    ).toBeInTheDocument();

    // A new try starts clean.
    await clickConnect();
    expect(screen.queryByText(/error_code/)).not.toBeInTheDocument();
  });

  it("un error de Meta sin datos no ofrece nada para copiar", () => {
    renderButton();
    metaSays("ERROR", {});
    expect(screen.getByRole("alert")).toHaveTextContent(
      "No se pudo completar la conexión con Meta.",
    );
    expect(screen.queryByRole("button", { name: /^Copiar/ })).not.toBeInTheDocument();
  });
});
