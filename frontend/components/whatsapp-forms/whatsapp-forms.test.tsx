import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { ReactNode } from "react";
import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { FormCrosstab, useCrosstabPick } from "@/components/survey-stats/form-crosstab";
import { ROLE_ADMINISTRATOR } from "@/lib/api/account";
import type { Message } from "@/lib/api/conversations";
import type { WhatsappFormQuestion } from "@/lib/api/whatsapp-forms";

import { FormBuilder } from "./form-builder";
import { FormMessage, isFormMessage } from "./form-message";
import { FormPicker } from "./form-picker";
import { FormsView } from "./forms-view";
import { TemplateFormButtonField } from "./template-form-button";

let sent: Record<string, unknown> | null = null;
let created: Record<string, unknown> | null = null;
let previewed: Record<string, unknown> | null = null;
let crossQuery: URLSearchParams | null = null;

const formStats = {
  funnel: {
    messages: 2,
    failed: 0,
    reached: 2,
    delivered: 2,
    read: 2,
    answered: 1,
    pending: 1,
    delivery_rate: 100,
    read_rate: 100,
    response_rate: 50,
  },
  answers: { total: 1, contacts: 1, repeat_contacts: 0 },
  timing: { measured: 1, median_minutes: 90, within_hour: 0, within_day: 1, later: 0 },
  by_day: [{ date: "2026-12-12", sends: 2, answers: 1 }],
  by_weekday_hour: Array.from({ length: 7 }, () => Array<number>(24).fill(0)),
  sources: [{ key: "chat", label: null, messages: 2, reached: 2, read: 2, answered: 1, response_rate: 50, answers: 1 }],
  questions: [
    {
      key: "field_a",
      label: "Nombre",
      type: "text",
      required: true,
      answered: 1,
      skipped: 0,
      answered_rate: 100,
      distinct: 1,
      top: [],
      recent: ["Ana"],
    },
    {
      key: "field_b",
      label: "Horarios",
      type: "multi",
      required: false,
      answered: 1,
      skipped: 0,
      answered_rate: 100,
      avg_picked: 1,
      options: [
        { option: "Mañana", count: 1, percent: 100 },
        { option: "Noche", count: 0, percent: 0 },
      ],
    },
  ],
  breakdown: [{ section: "Envíos", item: "Respondieron", value: 1, percent: 50 }],
};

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
  http.get("*/api/v1/accounts/1/forms/7/stats", () => HttpResponse.json({ form, ...formStats })),
  http.get("*/api/v1/accounts/1/forms/7/crosstab", ({ request }) => {
    crossQuery = new URL(request.url).searchParams;
    const turnoFirst = crossQuery.get("row") === "turno";
    const turno = { key: "turno", label: "Turno", options: ["Mañana", "Tarde"] };
    const cursos = { key: "cursos", label: "Cursos", options: ["Excel", "Inglés"] };
    return HttpResponse.json({
      row: turnoFirst ? turno : cursos,
      column: turnoFirst ? cursos : turno,
      total: 3,
      rows: [
        { option: turnoFirst ? "Mañana" : "Excel", total: 2, cells: [{ count: 2, percent: 100 }, { count: 0, percent: 0 }] },
        { option: turnoFirst ? "Tarde" : "Inglés", total: 1, cells: [{ count: 0, percent: 0 }, { count: 1, percent: 100 }] },
      ],
      column_totals: [
        { option: turnoFirst ? "Excel" : "Mañana", count: 2, percent: 66.7 },
        { option: turnoFirst ? "Inglés" : "Tarde", count: 1, percent: 33.3 },
      ],
    });
  }),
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
  crossQuery = null;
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
  it("lists the forms, opens one's statistics and submissions and prepares Meta's preview", async () => {
    wrap(<FormsView accountId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: /Inscripción 2027/ }));
    // Statistics first: each question by its type.
    expect(await screen.findByText("Contactos alcanzados")).toBeInTheDocument();
    expect(screen.getByText("Mañana").closest("li")).toHaveTextContent("1 · 100 %");
    expect(screen.getByText("Las últimas respuestas")).toBeInTheDocument();
    // One option question only: nothing to cross.
    expect(screen.getByText("Para cruzar hacen falta dos preguntas de opciones.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Exportar Excel/ }).getAttribute("href")).toContain(
      "/api/backend/api/v1/accounts/1/forms/7/stats/export?format=xlsx",
    );

    fireEvent.click(screen.getByRole("tab", { name: "Lo que mandaron" }));
    expect(await screen.findByText("Ana Pérez")).toBeInTheDocument();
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

describe("FormCrosstab", () => {
  const question = (key: string, type: WhatsappFormQuestion["type"], label: string, options: string[] | null) => ({
    key,
    type,
    label,
    help: null,
    required: false,
    options,
    contact_attribute: null,
    new_page: false,
  });
  const questions: WhatsappFormQuestion[] = [
    question("nombre", "text", "Nombre", null),
    question("turno", "choice", "Turno", ["Mañana", "Tarde"]),
    question("cursos", "multi", "Cursos", ["Excel", "Inglés"]),
  ];
  const query = { since: null, until: null, source: null };

  function Crosstab({ questions }: { questions: WhatsappFormQuestion[] }) {
    const pick = useCrosstabPick(questions);
    return <FormCrosstab accountId="1" formId={7} pick={pick} query={query} />;
  }

  it("crosses the first two option questions and swaps them when picked", async () => {
    wrap(<Crosstab questions={questions} />);
    expect(await screen.findByRole("columnheader", { name: "Turno / Cursos" })).toBeInTheDocument();
    expect(crossQuery?.get("row")).toBe("turno");
    expect(crossQuery?.get("column")).toBe("cursos");
    const morning = screen.getByRole("cell", { name: "Mañana" }).closest("tr")!;
    expect(within(morning).getAllByRole("cell").map((c) => c.textContent)).toEqual([
      "Mañana",
      "2(100 %)",
      "0(0 %)",
      "2",
    ]);
    const total = screen.getAllByRole("cell", { name: "Total" })[0]!.closest("tr")!;
    expect(total).toHaveTextContent("2(66,7 %)");
    expect(screen.getByRole("link", { name: /Exportar CSV/ }).getAttribute("href")).toContain(
      "/api/backend/api/v1/accounts/1/forms/7/crosstab/export?row=turno&column=cursos&format=csv",
    );

    // The rows take the columns' question: they swap. The last table isn't
    // shown for the new pair while it loads.
    fireEvent.change(screen.getByLabelText("Filas"), { target: { value: "cursos" } });
    expect(screen.queryByRole("columnheader", { name: "Turno / Cursos" })).toBeNull();
    await waitFor(() => expect(crossQuery?.get("row")).toBe("cursos"));
    expect(crossQuery?.get("column")).toBe("turno");
    expect(await screen.findByRole("columnheader", { name: "Cursos / Turno" })).toBeInTheDocument();
  });

  it("explains that crossing needs two option questions", () => {
    wrap(<Crosstab questions={questions.slice(0, 2)} />);
    expect(screen.getByText("Para cruzar hacen falta dos preguntas de opciones.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Filas")).toBeNull();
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
