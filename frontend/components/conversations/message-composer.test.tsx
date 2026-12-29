import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { usePendingMessages } from "@/lib/api/conversations";

import { PendingMessageBubble } from "./message-bubble";
import { MessageComposer } from "./message-composer";
import { chooseListboxOption } from "@/components/ui/listbox-test-utils";

vi.mock("@/lib/api/uploads", () => ({
  uploadAttachment: vi.fn(async (_accountId: string, file: File) => ({
    external_url: `http://store.test/${file.name}`,
    file_type: "file",
  })),
}));

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function ChatWithPending() {
  const pending = usePendingMessages("1", 1);
  return (
    <>
      {pending.map((p) => (
        <PendingMessageBubble
          key={p.mutationId}
          accountId="1"
          displayId={1}
          pending={p}
        />
      ))}
      <MessageComposer accountId="1" displayId={1} />
    </>
  );
}

describe("MessageComposer files", () => {
  it("offers the clip and the microphone where they reach the customer", () => {
    for (const channel of ["Channel::FacebookPage", "Channel::Telegram"]) {
      wrap(<MessageComposer accountId="1" displayId={1} channel={channel} />);
      expect(screen.getByRole("button", { name: "Adjuntar archivos" })).toBeEnabled();
      expect(screen.getByRole("button", { name: "Grabar un audio" })).toBeInTheDocument();
      cleanup();
    }
    wrap(<MessageComposer accountId="1" displayId={1} channel="Channel::TwilioSms" />);
    expect(screen.getByRole("button", { name: "Adjuntar archivos" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Grabar un audio" })).toBeNull();
  });
});

describe("MessageComposer instant send", () => {
  it("shows each message at once and sends them in order, one at a time", async () => {
    const sent: unknown[] = [];
    const answers: Array<() => void> = [];
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.post("*/conversations/1/messages", async ({ request }) => {
        sent.push(((await request.json()) as { content: string }).content);
        await new Promise<void>((resolve) => answers.push(resolve));
        return HttpResponse.json({ id: sent.length });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<ChatWithPending />);
      const box = screen.getByLabelText("Respuesta");
      for (const text of ["Hola", "Cómo estás"]) {
        fireEvent.change(box, { target: { value: text } });
        fireEvent.keyDown(box, { key: "Enter" });
        expect(box).toHaveValue("");
        expect(await screen.findByText(text)).toBeInTheDocument();
      }
      await waitFor(() => expect(sent).toEqual(["Hola"]));

      answers[0]();
      await waitFor(() => expect(sent).toEqual(["Hola", "Cómo estás"]));
      await waitFor(() => expect(screen.queryByText("Hola")).toBeNull());

      answers[1]();
      await waitFor(() => expect(screen.queryByText("Cómo estás")).toBeNull());
    } finally {
      server.close();
    }
  });

  it("keeps a failed message to retry or discard", async () => {
    let attempts = 0;
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.post("*/conversations/1/messages", () => {
        attempts += 1;
        return attempts === 1
          ? HttpResponse.json({ message: "Fuera de la ventana" }, { status: 422 })
          : HttpResponse.json({ id: 2 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<ChatWithPending />);
      const box = screen.getByLabelText("Respuesta");
      fireEvent.change(box, { target: { value: "Hola" } });
      fireEvent.keyDown(box, { key: "Enter" });
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Fuera de la ventana",
      );

      fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
      await waitFor(() => expect(attempts).toBe(2));
      await waitFor(() => expect(screen.queryByText("Hola")).toBeNull());
    } finally {
      server.close();
    }
  });
});

describe("MessageComposer attachments", () => {
  it("Enter envía y Shift+Enter deja escribir otra línea", async () => {
    const sent: unknown[] = [];
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.post("*/conversations/1/messages", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ id: 1 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<MessageComposer accountId="1" displayId={1} />);
      const box = screen.getByLabelText("Respuesta");
      fireEvent.change(box, { target: { value: "Hola" } });

      fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
      expect(sent).toEqual([]);

      fireEvent.keyDown(box, { key: "Enter" });
      await waitFor(() => expect(sent).toHaveLength(1));
    } finally {
      server.close();
    }
  });

  it("uploads several picked files and shows one chip per file", async () => {
    const { container } = wrap(
      <MessageComposer accountId="1" displayId={1} />,
    );
    const input = container.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement;

    const f1 = new File(["a"], "uno.txt", { type: "text/plain" });
    const f2 = new File(["b"], "dos.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [f1, f2] } });

    expect(await screen.findByText("uno.txt")).toBeInTheDocument();
    expect(await screen.findByText("dos.pdf")).toBeInTheDocument();

    // Removing one leaves the other.
    fireEvent.click(screen.getByLabelText("Quitar uno.txt"));
    expect(screen.queryByText("uno.txt")).not.toBeInTheDocument();
    expect(screen.getByText("dos.pdf")).toBeInTheDocument();
  });

  it("encuentra el botón Enviar fuera del cuadro de texto, abajo a la derecha en la fila de acciones, está deshabilitado sin texto y envía con texto", async () => {
    const sent: unknown[] = [];
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.post("*/conversations/1/messages", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ id: 1 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<MessageComposer accountId="1" displayId={1} />);
      const box = screen.getByLabelText("Respuesta");
      const sendBtn = screen.getByRole("button", { name: "Enviar" });
      const privateBtn = screen.getByRole("button", { name: "Nota privada" });

      expect(sendBtn).toBeDisabled();
      expect(sendBtn).toHaveAttribute("title", "Enviar");
      expect(box).not.toHaveClass("pr-12");
      expect(box).not.toHaveClass("py-[13px]");
      expect(privateBtn.parentElement).toContainElement(sendBtn);
      expect(privateBtn.parentElement).not.toContainElement(box);

      fireEvent.change(box, { target: { value: "Respuesta desde el botón" } });
      expect(sendBtn).not.toBeDisabled();

      fireEvent.click(sendBtn);
      await waitFor(() => expect(sent).toHaveLength(1));
      expect(box).toHaveValue("");
      expect(sendBtn).toBeDisabled();
    } finally {
      server.close();
    }
  });

  it("crece con líneas vacías (Shift+Enter) sin mostrar scroll hasta superar el alto máximo", () => {
    wrap(<MessageComposer accountId="1" displayId={1} />);
    const box = screen.getByLabelText("Respuesta") as HTMLTextAreaElement;

    let mockedScrollHeight = 60;
    Object.defineProperty(box, "scrollHeight", {
      configurable: true,
      get: () => mockedScrollHeight,
    });
    Object.defineProperty(box, "offsetHeight", {
      configurable: true,
      get: () => mockedScrollHeight + 2,
    });
    Object.defineProperty(box, "clientHeight", {
      configurable: true,
      get: () => mockedScrollHeight,
    });

    // 2 lines (Shift+Enter on empty): grows including 2px border, no scrollbar
    fireEvent.change(box, { target: { value: "\n" } });
    expect(box.style.height).toBe("62px");
    expect(box.style.overflowY).toBe("hidden");

    // 6 lines (140px scrollHeight + 2px border = 142px <= 144px): still no scrollbar
    mockedScrollHeight = 140;
    fireEvent.change(box, { target: { value: "\n\n\n\n\n" } });
    expect(box.style.height).toBe("142px");
    expect(box.style.overflowY).toBe("hidden");

    // 7 lines (160px scrollHeight + 2px border = 162px > 144px): caps at 144px and enables scroll
    mockedScrollHeight = 160;
    fireEvent.change(box, { target: { value: "\n\n\n\n\n\n" } });
    expect(box.style.height).toBe("144px");
    expect(box.style.overflowY).toBe("auto");
  });

  it("mide el texto sin encogerse, para que no se corran los mensajes de arriba", () => {
    wrap(<MessageComposer accountId="1" displayId={1} />);
    const box = screen.getByLabelText("Respuesta") as HTMLTextAreaElement;
    const composer = box.parentElement as HTMLElement;
    Object.defineProperty(composer, "offsetHeight", { get: () => 156 });
    let whileMeasuring = "";
    Object.defineProperty(box, "scrollHeight", {
      get: () => {
        whileMeasuring = composer.style.minHeight;
        return 60;
      },
    });

    fireEvent.change(box, { target: { value: "Dos\nrenglones" } });
    expect(whileMeasuring).toBe("156px");
    expect(composer.style.minHeight).toBe("");
  });
});

describe("MessageComposer plantillas de WhatsApp", () => {
  it("muestra el botón Plantilla solo en bandejas de WhatsApp", () => {
    const { unmount } = wrap(
      <MessageComposer
        accountId="1"
        displayId={1}
        inboxId={3}
        channel="Channel::Telegram"
      />,
    );
    expect(
      screen.queryByRole("button", { name: "Plantilla" }),
    ).not.toBeInTheDocument();
    unmount();

    wrap(
      <MessageComposer
        accountId="1"
        displayId={1}
        inboxId={3}
        channel="Channel::Whatsapp"
      />,
    );
    expect(
      screen.getByRole("button", { name: "Plantilla" }),
    ).toBeInTheDocument();
  });

  it("abre el selector de plantillas, reemplaza variables en la vista previa y envía con template_params", async () => {
    const sent: unknown[] = [];
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.get("*/inboxes/5/whatsapp/templates", () =>
        HttpResponse.json({
          templates: [
            {
              name: "confirmacion_turno",
              language: "es",
              status: "APPROVED",
              category: "UTILITY",
              body_text: "Hola {{1}}, te esperamos el {{2}}.",
              variables: [1, 2],
            },
          ],
          last_updated: 1763050000,
        }),
      ),
      http.post("*/conversations/1/messages", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ id: 10 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(
        <MessageComposer
          accountId="1"
          displayId={1}
          inboxId={5}
          channel="Channel::Whatsapp"
        />,
      );

      fireEvent.click(screen.getByRole("button", { name: "Plantilla" }));

      expect(
        await screen.findByText("Meta cobra cada plantilla que entrega."),
      ).toBeInTheDocument();

      await chooseListboxOption("Elegir plantilla", "confirmacion_turno");

      const sendBtn = screen.getByRole("button", { name: "Enviar" });
      expect(sendBtn).toBeDisabled();

      fireEvent.change(screen.getByLabelText("Variable {{1}}"), {
        target: { value: "Ana" },
      });
      fireEvent.change(screen.getByLabelText("Variable {{2}}"), {
        target: { value: "martes 10:00" },
      });

      expect(
        screen.getByText("Hola Ana, te esperamos el martes 10:00."),
      ).toBeInTheDocument();
      expect(sendBtn).not.toBeDisabled();

      fireEvent.click(sendBtn);

      await waitFor(() => expect(sent).toHaveLength(1));
      expect(sent[0]).toEqual({
        content: "Hola Ana, te esperamos el martes 10:00.",
        content_attributes: { echo_id: expect.any(String) },
        message_type: "outgoing",
        private: false,
        template_params: {
          name: "confirmacion_turno",
          language: "es",
          processed_params: {
            body: {
              "1": "Ana",
              "2": "martes 10:00",
            },
          },
        },
      });
    } finally {
      server.close();
    }
  });

  it("muestra el aviso de 24 h y destaca el botón Plantilla cuando can_reply es false", () => {
    wrap(
      <MessageComposer
        accountId="1"
        displayId={1}
        inboxId={5}
        channel="Channel::Whatsapp"
        canReply={false}
      />,
    );

    expect(
      screen.getByText(
        "Pasaron 24 h desde el último mensaje del contacto. Solo podés mandar una plantilla.",
      ),
    ).toBeInTheDocument();

    const box = screen.getByLabelText("Respuesta");
    expect(box).toBeDisabled();
    expect(box).toHaveAttribute(
      "placeholder",
      "Pasaron 24 h desde el último mensaje del contacto. Solo podés mandar una plantilla.",
    );

    const templateBtn = screen.getByRole("button", { name: "Plantilla" });
    expect(templateBtn).toHaveAttribute("data-highlighted", "true");
    expect(templateBtn).toHaveClass("border-neon");
  });
});

describe("MessageComposer programar (F5)", () => {
  function inAnHour(): string {
    const d = new Date(Date.now() + 60 * 60 * 1000);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  it("programa el texto para más tarde en vez de mandarlo", async () => {
    const scheduled: Array<Record<string, unknown>> = [];
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.get("*/conversations/1/scheduled_messages", () => HttpResponse.json({ payload: [] })),
      http.post("*/conversations/1/scheduled_messages", async ({ request }) => {
        scheduled.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ id: 1 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(<MessageComposer accountId="1" displayId={1} />);
      const box = screen.getByLabelText("Respuesta");
      fireEvent.change(box, { target: { value: "¿Seguís interesado?" } });

      fireEvent.click(screen.getByRole("button", { name: "Programar mensaje" }));
      const when = screen.getByLabelText("Fecha y hora");
      expect(when).not.toHaveValue("");
      const local = inAnHour();
      fireEvent.change(when, { target: { value: local } });
      fireEvent.click(screen.getByRole("button", { name: "Programar" }));

      await waitFor(() => expect(scheduled).toHaveLength(1));
      expect(scheduled[0]).toEqual({
        content: "¿Seguís interesado?",
        scheduled_at: new Date(local).toISOString(),
      });
      await waitFor(() => expect(box).toHaveValue(""));
      expect(screen.queryByLabelText("Fecha y hora")).toBeNull();
    } finally {
      server.close();
    }
  });

  it("en WhatsApp dice hasta cuándo sale texto libre y no deja programarlo después", async () => {
    const closesAt = Math.floor(Date.now() / 1000) + 2 * 3600;
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.get("*/conversations/1/scheduled_messages", () => HttpResponse.json({ payload: [] })),
      http.get("*/accounts/1/conversations/1", () =>
        HttpResponse.json({
          id: 1,
          inbox_id: 5,
          can_reply: true,
          schedule_text_until: closesAt,
          meta: { channel: "Channel::Whatsapp" },
        }),
      ),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(
        <MessageComposer accountId="1" displayId={1} inboxId={5} channel="Channel::Whatsapp" />,
      );
      fireEvent.change(screen.getByLabelText("Respuesta"), { target: { value: "hola" } });
      // It shows once the conversation says until when.
      fireEvent.click(await screen.findByRole("button", { name: "Programar mensaje" }));

      const hint = await screen.findByText(/el texto libre se puede programar hasta el/);
      const when = screen.getByLabelText("Fecha y hora");
      const confirm = screen.getByRole("button", { name: "Programar" });

      fireEvent.change(when, { target: { value: inAnHour() } });
      expect(confirm).not.toBeDisabled();

      // A time that already went by isn't taken either.
      fireEvent.change(when, { target: { value: "2020-01-01T10:00" } });
      expect(confirm).toBeDisabled();

      const late = new Date((closesAt + 3600) * 1000);
      const pad = (n: number) => String(n).padStart(2, "0");
      fireEvent.change(when, {
        target: {
          value: `${late.getFullYear()}-${pad(late.getMonth() + 1)}-${pad(late.getDate())}T${pad(late.getHours())}:${pad(late.getMinutes())}`,
        },
      });
      expect(confirm).toBeDisabled();
      expect(hint).toHaveClass("text-warning");
    } finally {
      server.close();
    }
  });

  it("en los últimos minutos de la ventana deja mandar el texto pero no programarlo", async () => {
    const closesAt = Math.floor(Date.now() / 1000) + 120;
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.get("*/conversations/1/scheduled_messages", () => HttpResponse.json({ payload: [] })),
      http.get("*/accounts/1/conversations/1", () =>
        HttpResponse.json({
          id: 1,
          inbox_id: 5,
          can_reply: true,
          schedule_text_until: closesAt,
          meta: { channel: "Channel::Whatsapp" },
        }),
      ),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    const start = Date.now();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(start);
    try {
      wrap(
        <MessageComposer accountId="1" displayId={1} inboxId={5} channel="Channel::Whatsapp" />,
      );
      await screen.findByRole("button", { name: "Programar mensaje" });

      vi.setSystemTime((closesAt + 60) * 1000);
      fireEvent.change(screen.getByLabelText("Respuesta"), { target: { value: "hola" } });

      expect(screen.queryByRole("button", { name: "Programar mensaje" })).toBeNull();
      expect(screen.getByRole("button", { name: "Enviar" })).not.toBeDisabled();
    } finally {
      vi.useRealTimers();
      server.close();
    }
  });

  it("programa una plantilla desde su selector", async () => {
    const scheduled: Array<Record<string, unknown>> = [];
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.get("*/conversations/1/scheduled_messages", () => HttpResponse.json({ payload: [] })),
      http.get("*/inboxes/5/whatsapp/templates", () =>
        HttpResponse.json({
          templates: [
            {
              name: "recordatorio",
              language: "es",
              status: "APPROVED",
              category: "UTILITY",
              body_text: "Hola {{1}}, ¿seguimos?",
              variables: [1],
            },
          ],
          last_updated: 1763050000,
        }),
      ),
      http.post("*/conversations/1/scheduled_messages", async ({ request }) => {
        scheduled.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ id: 2 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(
        <MessageComposer
          accountId="1"
          displayId={1}
          inboxId={5}
          channel="Channel::Whatsapp"
          canReply={false}
        />,
      );
      fireEvent.click(screen.getByRole("button", { name: "Plantilla" }));
      await chooseListboxOption("Elegir plantilla", "recordatorio");
      fireEvent.change(screen.getByLabelText("Variable {{1}}"), { target: { value: "Ana" } });

      fireEvent.click(screen.getByRole("button", { name: "Programar" }));
      const local = inAnHour();
      fireEvent.change(screen.getByLabelText("Fecha y hora"), { target: { value: local } });
      // The toggle gave way to the form's own button.
      fireEvent.click(screen.getByRole("button", { name: "Programar" }));

      await waitFor(() => expect(scheduled).toHaveLength(1));
      expect(scheduled[0]).toEqual({
        content: "Hola Ana, ¿seguimos?",
        scheduled_at: new Date(local).toISOString(),
        template_params: {
          name: "recordatorio",
          language: "es",
          processed_params: { body: { "1": "Ana" } },
        },
      });
    } finally {
      server.close();
    }
  });

  it("pide la imagen del encabezado, la muestra en la vista previa y la manda con la plantilla", async () => {
    const sent: unknown[] = [];
    const objectUrls = { create: URL.createObjectURL, revoke: URL.revokeObjectURL };
    URL.createObjectURL = vi.fn(() => "blob:flyer");
    URL.revokeObjectURL = vi.fn();
    const server = setupServer(
      http.get("*/canned_responses", () => HttpResponse.json([])),
      http.get("*/inboxes/5/whatsapp/templates", () =>
        HttpResponse.json({
          templates: [
            {
              name: "promo_flyer",
              language: "es",
              status: "APPROVED",
              category: "MARKETING",
              body_text: "Mirá la promo de {{1}}.",
              variables: [1],
              header_format: "IMAGE",
              header_text: null,
              header_variables: [],
            },
          ],
          last_updated: 1763050000,
        }),
      ),
      http.post("*/conversations/1/messages", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ id: 11 });
      }),
    );
    server.listen({ onUnhandledRequest: "bypass" });
    try {
      wrap(
        <MessageComposer
          accountId="1"
          displayId={1}
          inboxId={5}
          channel="Channel::Whatsapp"
        />,
      );
      fireEvent.click(screen.getByRole("button", { name: "Plantilla" }));
      await chooseListboxOption("Elegir plantilla", "promo_flyer");
      fireEvent.change(screen.getByLabelText("Variable {{1}}"), {
        target: { value: "diciembre" },
      });

      // Without its image the template can't go out.
      const sendBtn = screen.getByRole("button", { name: "Enviar" });
      expect(sendBtn).toBeDisabled();
      const preview = screen.getByTestId("whatsapp-template-preview");
      expect(within(preview).getByRole("img", { name: "Imagen" })).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText("Imagen del encabezado"), {
        target: { files: [new File(["png"], "flyer.png", { type: "image/png" })] },
      });
      expect(await screen.findByText("flyer.png")).toBeInTheDocument();
      expect(within(preview).getByRole("img", { name: "flyer.png" })).toHaveAttribute(
        "src",
        "blob:flyer",
      );
      expect(sendBtn).not.toBeDisabled();

      fireEvent.click(sendBtn);
      await waitFor(() => expect(sent).toHaveLength(1));
      expect(sent[0]).toEqual({
        content: "Mirá la promo de diciembre.",
        content_attributes: { echo_id: expect.any(String) },
        message_type: "outgoing",
        private: false,
        template_params: {
          name: "promo_flyer",
          language: "es",
          processed_params: {
            header: {
              media_url: "http://store.test/flyer.png",
              media_type: "image",
              media_name: "flyer.png",
            },
            body: { "1": "diciembre" },
          },
        },
      });
    } finally {
      server.close();
      URL.createObjectURL = objectUrls.create;
      URL.revokeObjectURL = objectUrls.revoke;
    }
  });
});

describe("MessageComposer on a website chat", () => {
  const request = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () => new Response("[]"),
  );

  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal("fetch", request);
    request.mockClear();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  function open(channel = "Channel::WebWidget") {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const ui = (displayId: number) => (
      <QueryClientProvider client={qc}>
        <MessageComposer accountId="1" displayId={displayId} channel={channel} />
      </QueryClientProvider>
    );
    const { rerender } = render(ui(1));
    return (displayId: number) => rerender(ui(displayId));
  }
  const type = (text: string) =>
    fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
  /** What the visitors' windows were told: the conversation and on or off. */
  const told = () =>
    request.mock.calls.flatMap(([url, init]) => {
      const id = /\/(\d+)\/toggle_typing_status/.exec(url)?.[1];
      return id ? [`${id} ${JSON.parse(String(init!.body)).typing_status}`] : [];
    });

  it("says that somebody is writing, and when they stop", () => {
    open();
    type("H");
    type("Ho");
    expect(told()).toEqual(["1 on"]); // Once lasts a while.
    for (const text of ["Hol", "Hola", "Hola,"]) {
      vi.advanceTimersByTime(4_000);
      type(text);
    }
    expect(told()).toEqual(["1 on", "1 on"]);
    vi.advanceTimersByTime(5_000);
    expect(told()).toEqual(["1 on", "1 on", "1 off"]);
  });

  it("stops on sending and on going to another conversation", () => {
    const go = open();
    type("Hola");
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter" });
    expect(told()).toEqual(["1 on", "1 off"]);
    type("Otra cosa");
    go(2);
    expect(told()).toEqual(["1 on", "1 off", "1 on", "1 off"]);
  });

  it("says nothing about a private note, or on other channels", () => {
    open();
    fireEvent.click(screen.getByRole("button", { name: "Nota privada" }));
    type("Ojo con este");
    expect(told()).toEqual([]);
    cleanup();
    open("Channel::Telegram");
    type("Hola");
    expect(told()).toEqual([]);
  });
});
