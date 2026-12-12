import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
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

import { ROLE_ADMINISTRATOR, ROLE_AGENT } from "@/lib/api/account";
import type { WhatsappTemplateFull } from "@/lib/api/whatsapp-templates";

import { WhatsappTemplatesPanel } from "./templates-panel";

let currentRole = ROLE_ADMINISTRATOR;
let templatesStore: WhatsappTemplateFull[] = [];

const INITIAL_TEMPLATES: WhatsappTemplateFull[] = [
  {
    id: "111",
    name: "recordatorio_turno",
    language: "es",
    status: "APPROVED",
    category: "UTILITY",
    body_text: "Hola {{1}}, tu turno es el {{2}}.",
    variables: [1, 2],
    components: [
      {
        type: "BODY",
        text: "Hola {{1}}, tu turno es el {{2}}.",
        example: { body_text: [["Ana", "martes 10:00"]] },
      },
    ],
  },
  {
    id: "222",
    name: "promo_verano",
    language: "es_AR",
    status: "REJECTED",
    category: "MARKETING",
    body_text: "¡Oferta de verano!",
    variables: [],
    rejected_reason: "INVALID_FORMAT",
    components: [{ type: "BODY", text: "¡Oferta de verano!" }],
  },
  {
    id: "333",
    name: "codigo_acceso",
    language: "es",
    status: "PENDING",
    category: "AUTHENTICATION",
    body_text: "Tu código es {{1}}.",
    variables: [1],
    components: [{ type: "BODY", text: "Tu código es {{1}}." }],
  },
  {
    id: "444",
    name: "campana_pausada",
    language: "pt_BR",
    status: "PAUSED",
    category: "MARKETING",
    body_text: "Novidades da semana",
    variables: [],
    components: [{ type: "BODY", text: "Novidades da semana" }],
  },
  {
    id: "555",
    name: "vieja_desactivada",
    language: "en_US",
    status: "DISABLED",
    category: "UTILITY",
    body_text: "Old template",
    variables: [],
    rejected_reason: "INCORRECT_CATEGORY",
    components: [{ type: "BODY", text: "Old template" }],
  },
];

const server = setupServer(
  http.get("*/api/v1/profile", () =>
    HttpResponse.json({
      data: {
        id: 1,
        name: "Admin",
        email: "admin@alostudio.test",
        accounts: [{ id: 1, name: "AloStudio", role: currentRole }],
      },
    }),
  ),
  http.get(
    "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates",
    ({ request }) => {
      const url = new URL(request.url);
      if (url.searchParams.get("status") === "all") {
        return HttpResponse.json({
          templates: templatesStore,
          last_updated: 1763050000,
        });
      }
      return HttpResponse.json({
        templates: templatesStore.filter((t) => t.status === "APPROVED"),
        last_updated: 1763050000,
      });
    },
  ),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
beforeEach(() => {
  currentRole = ROLE_ADMINISTRATOR;
  templatesStore = structuredClone(INITIAL_TEMPLATES);
});
afterEach(() => {
  vi.restoreAllMocks();
  server.resetHandlers();
});
afterAll(() => server.close());

function renderPanel() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <WhatsappTemplatesPanel accountId="1" inboxId={7} />
    </QueryClientProvider>,
  );
}

describe("WhatsappTemplatesPanel", () => {
  it("muestra la lista con estados, categorías, motivos de rechazo traducidos y oculta acciones de escritura a agentes", async () => {
    const { unmount } = renderPanel();

    expect(await screen.findByText("recordatorio_turno")).toBeInTheDocument();
    expect(screen.getByText("Aprobada")).toBeInTheDocument();
    expect(screen.getByText("Rechazada")).toBeInTheDocument();
    expect(screen.getByText("Pendiente")).toBeInTheDocument();
    expect(screen.getByText("Pausada")).toBeInTheDocument();
    expect(screen.getByText("Desactivada")).toBeInTheDocument();

    // Motivos traducidos (INVALID_FORMAT -> Formato inválido, INCORRECT_CATEGORY -> Categoría incorrecta)
    expect(screen.getByText(/Formato inválido/)).toBeInTheDocument();
    expect(screen.getByText(/Categoría incorrecta/)).toBeInTheDocument();

    // Admin ve botones de crear, editar y borrar
    expect(
      await screen.findByRole("button", { name: "Nueva plantilla" }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: "Editar" }).length,
    ).toBeGreaterThan(0);
    expect(
      screen.getAllByRole("button", { name: "Borrar" }).length,
    ).toBeGreaterThan(0);

    unmount();

    // Un agente solo ve la lista
    currentRole = ROLE_AGENT;
    renderPanel();
    expect(await screen.findByText("recordatorio_turno")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Nueva plantilla" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Editar" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Borrar" }),
    ).not.toBeInTheDocument();
  });

  it("valida el nombre en vivo, exige ejemplos por variable, muestra vista previa y arma components al crear", async () => {
    let sentPayload: Record<string, unknown> | null = null;
    server.use(
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates",
        async ({ request }) => {
          sentPayload = (await request.json()) as Record<string, unknown>;
          const created: WhatsappTemplateFull = {
            id: "999",
            name: String(sentPayload.name),
            language: String(sentPayload.language),
            category: String(sentPayload.category),
            status: "PENDING",
            body_text: "Hola {{1}}, te esperamos el {{2}}.",
            variables: [1, 2],
            components:
              sentPayload.components as WhatsappTemplateFull["components"],
          };
          templatesStore = [...templatesStore, created];
          return HttpResponse.json({
            result: { id: "999", status: "PENDING" },
            templates: templatesStore,
          });
        },
      ),
    );

    renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Nueva plantilla" }),
    );

    const nameInput = screen.getByLabelText(/Nombre/);
    fireEvent.change(nameInput, { target: { value: "Con Espacios!" } });

    // Validación en vivo del nombre
    expect(
      screen.getByText(
        /Usá solo minúsculas, números y guiones bajos \(_\), sin espacios/,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Guardar plantilla" }),
    ).toBeDisabled();

    fireEvent.change(nameInput, { target: { value: "confirmacion_curso" } });
    expect(
      screen.getByRole("button", { name: "Guardar plantilla" }),
    ).not.toBeDisabled();

    // Encabezado con variable
    fireEvent.change(screen.getByLabelText(/Encabezado/), {
      target: { value: "Turno {{1}}" },
    });
    fireEvent.change(screen.getByLabelText(/Ejemplo de encabezado/), {
      target: { value: "martes" },
    });

    // Cuerpo + botón "Agregar variable"
    const bodyInput = screen.getByLabelText(/Cuerpo/);
    fireEvent.change(bodyInput, { target: { value: "Hola" } });
    fireEvent.click(screen.getByRole("button", { name: "Agregar variable" }));
    expect(bodyInput).toHaveValue("Hola {{1}}");

    fireEvent.change(bodyInput, {
      target: { value: "Hola {{1}}, te esperamos el" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Agregar variable" }));
    expect(bodyInput).toHaveValue("Hola {{1}}, te esperamos el {{2}}");

    // Intentar guardar sin completar los ejemplos de variables falla antes de llamar a Meta
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
    expect(
      await screen.findByText(
        /Completá un ejemplo para cada variable del cuerpo/,
      ),
    ).toBeInTheDocument();
    expect(sentPayload).toBeNull();

    // Completar ejemplos y verificar vista previa en vivo
    fireEvent.change(screen.getByLabelText("Ejemplo {{1}}"), {
      target: { value: "Ana" },
    });
    fireEvent.change(screen.getByLabelText("Ejemplo {{2}}"), {
      target: { value: "martes 10:00" },
    });

    // Pie y botones (respuesta rápida, URL con variable y teléfono)
    fireEvent.change(screen.getByLabelText(/Pie/), {
      target: { value: "CTC Salto" },
    });

    fireEvent.click(screen.getByRole("button", { name: "+ Respuesta rápida" }));
    fireEvent.click(screen.getByRole("button", { name: "+ Botón URL" }));
    fireEvent.click(screen.getByRole("button", { name: "+ Botón teléfono" }));

    const btnTexts = screen.getAllByLabelText(/Texto del botón/);
    fireEvent.change(btnTexts[0], { target: { value: "Confirmo" } });
    fireEvent.change(btnTexts[1], { target: { value: "Ver curso" } });
    fireEvent.change(btnTexts[2], { target: { value: "Llamar" } });

    fireEvent.change(screen.getByLabelText(/URL/), {
      target: { value: "https://ctc.edu.uy/{{1}}" },
    });
    fireEvent.change(screen.getByLabelText(/Ejemplo de URL/), {
      target: { value: "excel" },
    });
    fireEvent.change(screen.getByLabelText(/Teléfono/), {
      target: { value: "+59847300000" },
    });

    // Vista previa con ejemplos reemplazando variables
    const preview = screen.getByTestId("whatsapp-template-preview");
    expect(within(preview).getByText("Turno martes")).toBeInTheDocument();
    expect(
      within(preview).getByText("Hola Ana, te esperamos el martes 10:00"),
    ).toBeInTheDocument();
    expect(within(preview).getByText("CTC Salto")).toBeInTheDocument();
    expect(within(preview).getByText("Confirmo")).toBeInTheDocument();

    // Guardar
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));

    await waitFor(() => expect(sentPayload).not.toBeNull());
    expect(sentPayload).toEqual({
      name: "confirmacion_curso",
      category: "UTILITY",
      language: "es",
      components: [
        {
          type: "HEADER",
          format: "TEXT",
          text: "Turno {{1}}",
          example: { header_text: ["martes"] },
        },
        {
          type: "BODY",
          text: "Hola {{1}}, te esperamos el {{2}}",
          example: { body_text: [["Ana", "martes 10:00"]] },
        },
        {
          type: "FOOTER",
          text: "CTC Salto",
        },
        {
          type: "BUTTONS",
          buttons: [
            { type: "QUICK_REPLY", text: "Confirmo" },
            {
              type: "URL",
              text: "Ver curso",
              url: "https://ctc.edu.uy/{{1}}",
              example: ["excel"],
            },
            {
              type: "PHONE_NUMBER",
              text: "Llamar",
              phone_number: "+59847300000",
            },
          ],
        },
      ],
    });

    // Cierra el editor, muestra el aviso de revisión de Meta y refresca la lista
    expect(
      await screen.findByText(
        "Meta la revisa; puede tardar de minutos a horas.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText("confirmacion_curso")).toBeInTheDocument();
  });

  it("muestra el message del 422 cuando Meta rechaza el guardado", async () => {
    server.use(
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates",
        () =>
          HttpResponse.json(
            { message: "El nombre ya existe en ese idioma." },
            { status: 422 },
          ),
      ),
    );

    renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Nueva plantilla" }),
    );
    fireEvent.change(screen.getByLabelText(/Nombre/), {
      target: { value: "recordatorio_turno" },
    });
    fireEvent.change(screen.getByLabelText(/Cuerpo/), {
      target: { value: "Hola" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));

    expect(
      await screen.findByText("El nombre ya existe en ese idioma."),
    ).toBeInTheDocument();
  });

  it("borra una plantilla tras confirmar 'Se borra también en Meta'", async () => {
    let deletedId: string | null = null;
    server.use(
      http.delete(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates/:id",
        ({ params }) => {
          deletedId = String(params.id);
          templatesStore = templatesStore.filter((t) => t.id !== deletedId);
          return HttpResponse.json({ templates: templatesStore });
        },
      ),
    );

    const confirmSpy = vi
      .spyOn(window, "confirm")
      .mockImplementation(() => true);

    renderPanel();
    expect(await screen.findByText("promo_verano")).toBeInTheDocument();

    const deleteButtons = await screen.findAllByRole("button", {
      name: "Borrar",
    });
    fireEvent.click(deleteButtons[1]); // promo_verano (id 222)

    expect(confirmSpy).toHaveBeenCalledWith(
      expect.stringContaining("Se borra también en Meta"),
    );
    await waitFor(() => expect(deletedId).toBe("222"));
    await waitFor(() =>
      expect(screen.queryByText("promo_verano")).not.toBeInTheDocument(),
    );
  });

  it("edita una plantilla existente (nombre e idioma bloqueados) y permite actualizar desde Meta", async () => {
    let editedId: string | null = null;
    let editedBody: Record<string, unknown> | null = null;
    let synced = false;

    server.use(
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates/sync",
        () => {
          synced = true;
          return HttpResponse.json({ templates: templatesStore });
        },
      ),
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates/:id",
        async ({ params, request }) => {
          editedId = String(params.id);
          editedBody = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({
            result: { success: true },
            templates: templatesStore.map((t) =>
              t.id === editedId ? { ...t, status: "PENDING" } : t,
            ),
          });
        },
      ),
    );

    renderPanel();
    expect(await screen.findByText("recordatorio_turno")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Actualizar desde Meta" }),
    );
    await waitFor(() => expect(synced).toBe(true));

    const editButtons = screen.getAllByRole("button", { name: "Editar" });
    fireEvent.click(editButtons[0]); // recordatorio_turno (id 111)

    expect(screen.getByLabelText("Nombre")).toBeDisabled();
    expect(screen.getByLabelText("Idioma")).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Cuerpo"), {
      target: { value: "Hola {{1}}, reprogramamos para el {{2}}." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));

    await waitFor(() => expect(editedId).toBe("111"));
    expect(editedBody).toEqual({
      category: "UTILITY",
      components: [
        {
          type: "BODY",
          text: "Hola {{1}}, reprogramamos para el {{2}}.",
          example: { body_text: [["Ana", "martes 10:00"]] },
        },
      ],
    });
  });

  it("crea una plantilla con imagen en el encabezado: sube el ejemplo a Meta y guarda su handle", async () => {
    const uploaded: Record<string, FormDataEntryValue> = {};
    const append = FormData.prototype.append as (
      this: FormData,
      name: string,
      value: string | Blob,
      filename?: string,
    ) => void;
    vi.spyOn(FormData.prototype, "append").mockImplementation(function (
      this: FormData,
      name: string,
      value: string | Blob,
      filename?: string,
    ) {
      uploaded[name] = value as FormDataEntryValue;
      return filename === undefined
        ? append.call(this, name, value)
        : append.call(this, name, value, filename);
    });
    const objectUrls = { create: URL.createObjectURL, revoke: URL.revokeObjectURL };
    URL.createObjectURL = vi.fn(() => "blob:flyer");
    URL.revokeObjectURL = vi.fn();
    let sentPayload: Record<string, unknown> | null = null;
    server.use(
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates/header_sample",
        () => HttpResponse.json({ handle: "4::aW1hZ2Vu" }),
      ),
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates",
        async ({ request }) => {
          sentPayload = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({
            result: { id: "998", status: "PENDING" },
            templates: templatesStore,
          });
        },
      ),
    );

    try {
      renderPanel();
      fireEvent.click(
        await screen.findByRole("button", { name: "Nueva plantilla" }),
      );
      fireEvent.change(screen.getByLabelText(/Nombre/), {
        target: { value: "promo_flyer" },
      });
      fireEvent.click(screen.getByRole("radio", { name: "Imagen" }));
      expect(screen.getByRole("radio", { name: "Imagen" })).toHaveAttribute(
        "aria-checked",
        "true",
      );
      fireEvent.change(screen.getByLabelText(/Cuerpo/), {
        target: { value: "Mirá la promo de diciembre." },
      });

      // Sin el ejemplo Meta no la revisa: no se manda.
      fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
      expect(
        await screen.findByText(/Elegí el archivo de ejemplo del encabezado/),
      ).toBeInTheDocument();
      expect(sentPayload).toBeNull();
      const preview = screen.getByTestId("whatsapp-template-preview");
      expect(within(preview).getByRole("img", { name: "Imagen" })).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText("Imagen del encabezado"), {
        target: { files: [new File(["png"], "flyer.png", { type: "image/png" })] },
      });
      expect(await screen.findByText("flyer.png")).toBeInTheDocument();
      expect(uploaded.header_format).toBe("IMAGE");
      expect(within(preview).getByRole("img", { name: "flyer.png" })).toHaveAttribute(
        "src",
        "blob:flyer",
      );
      expect(
        screen.getByRole("button", { name: "Cambiar el ejemplo" }),
      ).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
      await waitFor(() => expect(sentPayload).not.toBeNull());
      expect(sentPayload).toEqual({
        name: "promo_flyer",
        category: "UTILITY",
        language: "es",
        components: [
          {
            type: "HEADER",
            format: "IMAGE",
            example: { header_handle: ["4::aW1hZ2Vu"] },
          },
          { type: "BODY", text: "Mirá la promo de diciembre." },
        ],
      });
    } finally {
      URL.createObjectURL = objectUrls.create;
      URL.revokeObjectURL = objectUrls.revoke;
    }
  });

  it("marca en la lista las plantillas con archivo y al editar una conserva el ejemplo que tiene Meta", async () => {
    const metaSample = "https://scontent.whatsapp.net/v/flyer.png";
    templatesStore = [
      {
        id: "666",
        name: "promo_flyer",
        language: "es",
        status: "APPROVED",
        category: "MARKETING",
        body_text: "Mirá la promo.",
        variables: [],
        header_format: "IMAGE",
        components: [
          {
            type: "HEADER",
            format: "IMAGE",
            example: { header_handle: [metaSample] },
          },
          { type: "BODY", text: "Mirá la promo." },
        ],
      },
    ];
    let editedBody: Record<string, unknown> | null = null;
    server.use(
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates/:id",
        async ({ request }) => {
          editedBody = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({
            result: { success: true },
            templates: templatesStore,
          });
        },
      ),
    );

    renderPanel();
    const row = (await screen.findByText("promo_flyer")).closest("li") as HTMLElement;
    expect(within(row).getByText("Imagen")).toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "Editar" }));
    expect(screen.getByRole("radio", { name: "Imagen" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    expect(
      within(screen.getByTestId("whatsapp-template-preview")).getByRole("img", {
        name: "Imagen",
      }),
    ).toHaveAttribute("src", metaSample);

    fireEvent.change(screen.getByLabelText("Cuerpo"), {
      target: { value: "Mirá la promo de enero." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
    await waitFor(() => expect(editedBody).not.toBeNull());
    expect(editedBody).toEqual({
      category: "MARKETING",
      components: [
        { type: "HEADER", format: "IMAGE", example: { header_handle: [metaSample] } },
        { type: "BODY", text: "Mirá la promo de enero." },
      ],
    });
  });
});

describe("Botón que abre un formulario (F20)", () => {
  const forms = {
    payload: [
      {
        id: 7,
        title: "Inscripción 2027",
        intro: null,
        message: "Completá tus datos.",
        cta: "Inscribirme",
        questions: [],
        responses: 0,
        created_at: null,
      },
    ],
  };

  it("crea la plantilla con el formulario elegido", async () => {
    let sentPayload: Record<string, unknown> | null = null;
    server.use(
      http.get("*/api/v1/accounts/:accountId/forms", () => HttpResponse.json(forms)),
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates",
        async ({ request }) => {
          sentPayload = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({
            result: { id: "999", status: "PENDING" },
            templates: templatesStore,
          });
        },
      ),
    );

    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: "Nueva plantilla" }));
    fireEvent.change(screen.getByLabelText(/Nombre/), { target: { value: "inscripcion" } });
    fireEvent.change(screen.getByLabelText(/Cuerpo/), {
      target: { value: "Abrimos las inscripciones." },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ Botón formulario" }));
    // One per template.
    expect(screen.getByRole("button", { name: "+ Botón formulario" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Texto del botón"), {
      target: { value: "Inscribirme" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
    expect(await screen.findByText("Elegí el formulario del botón.")).toBeInTheDocument();
    expect(sentPayload).toBeNull();

    await screen.findByRole("option", { name: "Inscripción 2027" });
    fireEvent.change(screen.getByLabelText("Formulario que abre"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
    await waitFor(() => expect(sentPayload).not.toBeNull());
    const components = (sentPayload as unknown as { components: unknown[] }).components;
    expect(components.at(-1)).toEqual({
      type: "BUTTONS",
      buttons: [{ type: "FLOW", text: "Inscribirme", form_id: 7 }],
    });
  });

  it("al editar una plantilla conserva el formulario que tiene en Meta", async () => {
    let editedBody: Record<string, unknown> | null = null;
    const flowButton = {
      type: "FLOW" as const,
      text: "Inscribirme",
      flow_id: "1234",
      flow_action: "NAVIGATE",
      navigate_screen: "PAGE_A",
    };
    templatesStore = [
      {
        id: "666",
        name: "inscripcion",
        language: "es",
        status: "APPROVED",
        category: "MARKETING",
        body_text: "Abrimos las inscripciones.",
        variables: [],
        components: [
          { type: "BODY", text: "Abrimos las inscripciones." },
          { type: "BUTTONS", buttons: [flowButton] },
        ],
      },
    ];
    server.use(
      http.get("*/api/v1/accounts/:accountId/forms", () => HttpResponse.json(forms)),
      http.post(
        "*/api/v1/accounts/:accountId/inboxes/:inboxId/whatsapp/templates/:id",
        async ({ request }) => {
          editedBody = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({ result: { success: true }, templates: templatesStore });
        },
      ),
    );

    renderPanel();
    expect(await screen.findByText("inscripcion")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Editar" })[0]);
    expect(screen.getByLabelText("Formulario que abre")).toHaveValue("");
    expect(
      screen.getByRole("option", { name: "El formulario que ya tiene en Meta" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Guardar plantilla" }));
    await waitFor(() => expect(editedBody).not.toBeNull());
    expect((editedBody as unknown as { components: unknown[] }).components).toEqual([
      { type: "BODY", text: "Abrimos las inscripciones." },
      { type: "BUTTONS", buttons: [flowButton] },
    ]);
  });
});
