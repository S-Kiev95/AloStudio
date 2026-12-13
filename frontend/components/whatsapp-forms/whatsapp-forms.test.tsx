import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { ROLE_ADMINISTRATOR } from "@/lib/api/account";
import type { Message } from "@/lib/api/conversations";

import { FormBuilder } from "./form-builder";
import { FormMessage, isFormMessage } from "./form-message";
import { FormPicker } from "./form-picker";
import { FormsView } from "./forms-view";
import { TemplateFormButtonField } from "./template-form-button";

let sent: Record<string, unknown> | null = null;
let created: Record<string, unknown> | null = null;
let previewed: Record<string, unknown> | null = null;

const form = {
  id: 7,
  title: "Inscripción 2027",
  intro: null,
  message: "Completá tus datos para inscribirte.",
  cta: "Inscribirme",
  questions: [
    {
      key: "field_a",
      type: "text",
      label: "Nombre",
      help: null,
      required: true,
      options: null,
      contact_attribute: null,
      new_page: false,
    },
    {
      key: "field_b",
      type: "multi",
      label: "Horarios",
      help: null,
      required: false,
      options: ["Mañana", "Noche"],
      contact_attribute: null,
      new_page: true,
    },
  ],
  responses: 1,
  created_at: "2026-12-12T10:00:00Z",
};

const server = setupServer(
  http.get("*/api/v1/profile", () =>
    HttpResponse.json({
      data: {
        id: 1,
        name: "Admin",
        email: "admin@alostudio.test",
        accounts: [{ id: 1, name: "AloStudio", role: ROLE_ADMINISTRATOR }],
      },
    }),
  ),
  http.get("*/api/v1/accounts/1/forms", () => HttpResponse.json({ payload: [form] })),
  http.post("*/api/v1/accounts/1/forms", async ({ request }) => {
    created = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ ...form, id: 8, ...created, responses: 0 });
  }),
  http.get("*/api/v1/accounts/1/forms/7", () =>
    HttpResponse.json({
      ...form,
      summary: [
        {
          key: "field_b",
          label: "Horarios",
          type: "multi",
          results: [
            { option: "Mañana", count: 1 },
            { option: "Noche", count: 0 },
          ],
        },
      ],
      submissions: [
        {
          id: 1,
          contact_id: 3,
          contact_name: "Ana Pérez",
          phone_number: "+59899111222",
          conversation_id: 8,
          answers: { field_a: "Ana", field_b: ["Mañana"] },
          submitted_at: "2026-12-12T11:00:00Z",
        },
      ],
    }),
  ),
  http.get("*/api/v1/accounts/1/inboxes", () =>
    HttpResponse.json({
      payload: [
        // Like the real list: it doesn't carry a WhatsApp inbox's provider.
        { id: 3, channel_id: 1, name: "WhatsApp CTC", channel_type: "Channel::Whatsapp" },
        { id: 4, channel_id: 2, name: "Correo", channel_type: "Channel::Email" },
      ],
    }),
  ),
  http.post("*/api/v1/accounts/1/forms/7/preview", async ({ request }) => {
    previewed = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({
      preview_url: "https://business.facebook.com/wa/manage/flows/55/preview/?token=x",
    });
  }),
  http.post("*/api/v1/accounts/1/conversations/9/whatsapp/form", async ({ request }) => {
    sent = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ id: 50 });
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => {
  server.resetHandlers();
  sent = null;
  created = null;
  previewed = null;
});
afterAll(() => server.close());

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const baseMessage = {
  id: 1,
  content: "texto",
  message_type: 1,
  content_type: "text",
  status: "sent",
  created_at: 1,
  private: false,
} as unknown as Message;

describe("FormBuilder", () => {
  it("writes a form with an option question and a second page", async () => {
    let made: number | null = null;
    wrap(<FormBuilder accountId="1" onCreated={(f) => (made = f.id)} />);
    const create = screen.getByRole("button", { name: "Crear formulario" });
    expect(create).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Título"), { target: { value: "Inscripción" } });
    fireEvent.change(screen.getByLabelText("Texto del botón"), {
      target: { value: "Inscribirme" },
    });
    fireEvent.change(screen.getByLabelText("Mensaje del chat"), {
      target: { value: "Completá tus datos." },
    });
    fireEvent.change(screen.getByLabelText("Tipo de respuesta"), { target: { value: "choice" } });
    fireEvent.change(screen.getByLabelText("Pregunta"), { target: { value: "¿Qué curso?" } });
    fireEvent.click(screen.getByLabelText("Obligatoria"));
    // An option question needs two options.
    fireEvent.change(screen.getByLabelText("Opción 1"), { target: { value: "Excel" } });
    expect(create).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Opción 2"), { target: { value: "Inglés" } });
    expect(create).not.toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /Agregar pregunta/ }));
    const second = screen.getByRole("listitem", { name: "Pregunta 2" });
    fireEvent.change(within(second).getByLabelText("Tipo de respuesta"), {
      target: { value: "email" },
    });
    fireEvent.change(within(second).getByLabelText("Pregunta"), { target: { value: "Correo" } });
    fireEvent.change(
      within(second).getByLabelText("Guardar en un atributo del contacto (opcional)"),
      { target: { value: "email_inscripcion" } },
    );
    fireEvent.click(within(second).getByLabelText("Empieza una página nueva"));
    fireEvent.click(create);
    await waitFor(() =>
      expect(created).toEqual({
        title: "Inscripción",
        message: "Completá tus datos.",
        cta: "Inscribirme",
        questions: [
          {
            type: "choice",
            label: "¿Qué curso?",
            help: null,
            required: true,
            options: ["Excel", "Inglés"],
            contact_attribute: null,
            new_page: false,
          },
          {
            type: "email",
            label: "Correo",
            help: null,
            required: false,
            options: null,
            contact_attribute: "email_inscripcion",
            new_page: true,
          },
        ],
      }),
    );
    await waitFor(() => expect(made).toBe(8));
  });
});

describe("FormPicker", () => {
  it("sends the form chosen", async () => {
    let closed = false;
    wrap(<FormPicker accountId="1" displayId={9} onClose={() => (closed = true)} />);
    fireEvent.click(await screen.findByLabelText("Inscripción 2027"));
    expect(screen.getByText("2 preguntas")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Nuevo formulario/ })).toHaveAttribute(
      "href",
      "/accounts/1/forms",
    );
    fireEvent.click(screen.getByRole("button", { name: /Mandar/ }));
    await waitFor(() => expect(sent).toEqual({ form_id: 7 }));
    await waitFor(() => expect(closed).toBe(true));
  });

  it("on Instagram sends it as a link (F21)", async () => {
    let igSent: unknown = null;
    server.use(
      http.post("*/api/v1/accounts/1/conversations/9/instagram/form", async ({ request }) => {
        igSent = await request.json();
        return HttpResponse.json({ id: 1 });
      }),
    );
    wrap(<FormPicker accountId="1" displayId={9} channel="instagram" onClose={() => {}} />);
    fireEvent.click(await screen.findByLabelText("Inscripción 2027"));
    expect(screen.getByText(/botón que lo abre/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Mandar/ }));
    await waitFor(() => expect(igSent).toEqual({ form_id: 7 }));
  });
});

describe("FormMessage", () => {
  it("draws a sent form and what the contact sent back", () => {
    const sentForm = {
      ...baseMessage,
      content: "Completá tus datos.",
      content_attributes: {
        whatsapp_form: {
          form_id: 7,
          flow_id: "55",
          title: "Inscripción 2027",
          body: "Completá tus datos.",
          cta: "Inscribirme",
        },
      },
    } as unknown as Message;
    const response = {
      ...baseMessage,
      message_type: 0,
      content: "Inscripción 2027\nNombre: Ana",
      content_attributes: {
        form_response: {
          form_id: 7,
          title: "Inscripción 2027",
          answers: { field_a: "Ana" },
          items: [{ label: "Nombre", value: "Ana" }],
        },
      },
    } as unknown as Message;
    expect(isFormMessage(sentForm)).toBe(true);
    expect(isFormMessage(response)).toBe(true);
    expect(isFormMessage(baseMessage)).toBe(false);
    const { unmount } = render(<FormMessage message={sentForm} />);
    expect(screen.getByText("Inscribirme")).toBeInTheDocument();
    expect(screen.getByText("Completá tus datos.")).toBeInTheDocument();
    unmount();
    render(<FormMessage message={response} />);
    expect(screen.getByText("Respuesta al formulario")).toBeInTheDocument();
    expect(screen.getByText("Nombre")).toBeInTheDocument();
    expect(screen.getByText("Ana")).toBeInTheDocument();
  });
});

describe("FormsView", () => {
  it("lists the forms, opens one's submissions and prepares Meta's preview", async () => {
    wrap(<FormsView accountId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: /Inscripción 2027/ }));
    expect(await screen.findByText("Ana Pérez")).toBeInTheDocument();
    expect(screen.getByText("Lo que mandaron")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Horarios" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Exportar CSV/ })).toHaveAttribute(
      "href",
      "/api/backend/api/v1/accounts/1/forms/7/export?format=csv",
    );
    expect(await screen.findByRole("button", { name: /Borrar formulario/ })).toBeInTheDocument();

    fireEvent.click(await screen.findByRole("button", { name: /Preparar la vista previa/ }));
    expect(await screen.findByRole("link", { name: /Abrir la vista previa/ })).toHaveAttribute(
      "href",
      "https://business.facebook.com/wa/manage/flows/55/preview/?token=x",
    );
    expect(previewed).toEqual({ inbox_id: 3 });
  });
});

describe("TemplateFormButtonField", () => {
  it("chooses the form a template's button opens", async () => {
    let chosen: number | null = null;
    wrap(
      <TemplateFormButtonField
        accountId="1"
        idx={0}
        formId={null}
        hasMetaFlow={false}
        onChange={(id) => (chosen = id)}
      />,
    );
    const select = await screen.findByLabelText("Formulario que abre");
    await screen.findByRole("option", { name: "Inscripción 2027" });
    fireEvent.change(select, { target: { value: "7" } });
    expect(chosen).toBe(7);
  });
});
