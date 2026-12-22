import { fireEvent, render, screen, within, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { es } from "@/lib/i18n/web-chat/es";
import { ChatError, type ChatMessage } from "@/lib/web-chat/api";
import type { ChatView, PendingMessage } from "@/lib/web-chat/chat";
import type { ChatSettings } from "@/lib/web-chat/settings";

import { type ChatActions, ChatWindow } from "./chat-window";

const SETTINGS: ChatSettings = {
  title: "Florería Rosa",
  tagline: "",
  color: "#7a1f4b",
  greeting: "",
  ai: false,
  voice_seconds: 0,
  closed: false,
  closed_message: "",
  fields: [],
  attachments: true,
  end_conversation: true,
  allowed_domains: [],
  position: "right",
  launcher_text: "",
  locale: "es",
  theme: "light",
};

const NEW: ChatView = {
  open: true,
  visitor: "new",
  verified: false,
  loading: false,
  messages: [],
  pending: [],
  status: null,
  hasOlder: false,
  typing: null,
};

const said = (over: Partial<ChatMessage>): ChatMessage => ({
  id: 1,
  content: "Hola",
  message_type: 1,
  created_at: Math.floor(Date.now() / 1000),
  sender: { type: "agent", name: "Rosa" },
  attachments: [],
  ...over,
});

const failed = (error: ChatError, files: File[] = []): PendingMessage => ({
  key: "7",
  content: "Hola",
  files,
  uploaded: [],
  failed: error,
});

function show({
  settings = {},
  view = {},
  verification,
}: {
  settings?: Partial<ChatSettings>;
  view?: Partial<ChatView>;
  verification?: ChatActions["verification"];
} = {}) {
  const actions = {
    send: vi.fn(),
    introduce: vi.fn(),
    retry: vi.fn(),
    discard: vi.fn(),
    older: vi.fn(async () => {}),
    end: vi.fn(async () => {}),
    close: vi.fn(),
    verification,
  };
  const ui = (
    <ChatWindow
      settings={{ ...SETTINGS, ...settings }}
      text={es}
      locale="es"
      view={{ ...NEW, ...view }}
      actions={actions}
    />
  );
  return { actions, ...render(ui) };
}

const box = () => screen.getByLabelText(es.write);

beforeEach(() => {
  Element.prototype.scrollTo = vi.fn() as never; // Not in jsdom.
});
afterEach(() => {
  delete (Element.prototype as { scrollTo?: unknown }).scrollTo;
});

describe("the chat's window", () => {
  it("greets, and sends with Enter what they write", () => {
    const { actions } = show();
    expect(screen.getByText(es.greeting)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: es.send })).toBeDisabled();

    fireEvent.change(box(), { target: { value: "  Hola\n" } });
    fireEvent.keyDown(box(), { key: "Enter", shiftKey: true }); // A new line.
    fireEvent.keyDown(box(), { key: "Enter", isComposing: true }); // Japanese, picking a word.
    expect(actions.send).not.toHaveBeenCalled();
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(actions.send.mock.calls).toEqual([["Hola", []]]);
    expect(box()).toHaveValue("");
  });

  it("asks first what the business wants to know", () => {
    const { actions } = show({
      settings: {
        fields: [
          { name: "name", required: true },
          { name: "email", required: false },
        ],
      },
    });
    expect(screen.queryByLabelText(es.write)).toBeNull();
    const name = screen.getByLabelText(es.name);
    expect(name).toBeRequired();
    expect(screen.getByLabelText(/Correo electrónico/)).not.toBeRequired();

    fireEvent.change(name, { target: { value: " Ana " } });
    fireEvent.click(screen.getByRole("button", { name: es.start }));
    // What they left blank doesn't travel.
    expect(actions.introduce).toHaveBeenCalledWith({ name: "Ana" });
    expect(box()).toBeInTheDocument();
  });

  it("doesn't ask again to whoever already wrote", () => {
    show({
      settings: { fields: [{ name: "name", required: true }] },
      view: { visitor: "returning", messages: [said({})] },
    });
    expect(box()).toBeInTheDocument();
  });

  it("takes up to five files, of 10 MB each", () => {
    const { container, actions } = show();
    const picker = container.querySelector("input[type=file]")!;
    const file = (name: string, size = 1) => {
      const f = new File(["x"], name);
      Object.defineProperty(f, "size", { value: size });
      return f;
    };
    fireEvent.change(picker, { target: { files: [file("a.pdf"), file("$&.pdf", 11_000_000)] } });
    expect(screen.getByRole("alert")).toHaveTextContent("$&.pdf: el archivo supera los 10 MB.");
    fireEvent.change(picker, { target: { files: ["b", "c", "d", "e", "f"].map((n) => file(n)) } });
    expect(screen.getByRole("alert")).toHaveTextContent(es.tooManyFiles);
    fireEvent.click(screen.getByRole("button", { name: "Quitar e" }));

    fireEvent.click(screen.getByRole("button", { name: es.send }));
    const [text, files] = actions.send.mock.calls[0];
    expect(text).toBe("");
    expect(files.map((f: File) => f.name)).toEqual(["a.pdf", "b", "c", "d"]);
  });

  it("offers to try again only what can go out", () => {
    const first = show({ view: { pending: [failed(new ChatError(0))] } });
    fireEvent.click(screen.getByRole("button", { name: es.retry }));
    expect(first.actions.retry).toHaveBeenCalledWith("7");
    first.unmount();

    const file = new File(["x"], "virus.exe");
    const second = show({ view: { pending: [failed(new ChatError(422, "file_type"), [file])] } });
    expect(screen.getByRole("alert")).toHaveTextContent("virus.exe: ese tipo de archivo");
    expect(screen.queryByRole("button", { name: es.retry })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: es.discard }));
    expect(second.actions.discard).toHaveBeenCalledWith("7");
  });

  it("says that an AI answers, until a person does", () => {
    const ai = said({ sender: { type: "ai", name: "Rosi" } });
    const { unmount } = show({ settings: { ai: true }, view: { messages: [ai] } });
    expect(screen.getByText("Rosi · Asistente con IA")).toBeInTheDocument();
    expect(screen.getByText(es.aiNotice)).toBeInTheDocument();
    unmount();

    show({ settings: { ai: true }, view: { messages: [ai, said({ id: 2 })] } });
    expect(screen.queryByText(es.aiNotice)).toBeNull();
  });

  it("stops saying it once the AI hands the chat to the team", () => {
    const ai = said({ sender: { type: "ai", name: "Rosi" } });
    const held = show({ settings: { ai: true }, view: { messages: [ai], status: "pending" } });
    expect(screen.getByText(es.aiNotice)).toBeInTheDocument();
    held.unmount();

    show({ settings: { ai: true }, view: { messages: [ai], status: "open" } });
    expect(screen.queryByText(es.aiNotice)).toBeNull();
  });

  it("signs for the business when who answers has no name", () => {
    const nameless = said({ sender: { type: "agent", name: "" } });
    const { unmount } = show({ view: { messages: [nameless] } });
    expect(within(screen.getByRole("log")).getByText("Florería Rosa")).toBeInTheDocument();
    unmount();

    show({ view: { typing: { name: "" } } });
    const writing = es.typing.replace("{name}", "Florería Rosa");
    expect(screen.getByText(writing)).toBeInTheDocument();
  });

  it("says when nobody is there, until somebody answers", () => {
    const closed = { closed: true, closed_message: "Volvemos a las 9." };
    const { unmount } = show({ settings: closed });
    expect(screen.getByText("Volvemos a las 9.")).toBeInTheDocument();
    unmount();
    show({ settings: closed, view: { messages: [said({})] } });
    expect(screen.queryByText("Volvemos a las 9.")).toBeNull();
  });

  it("turns addresses into links, and nothing else into anything", () => {
    show({
      view: { messages: [said({ content: "<b>Mirá</b> www.rosa.uy/ramos, o javascript:alert(1)" })] },
    });
    const log = within(screen.getByRole("log"));
    expect(log.getAllByRole("link")).toHaveLength(1);
    expect(log.getByRole("link")).toHaveAttribute("href", "https://www.rosa.uy/ramos");
    expect(log.getByText(/<b>Mirá<\/b>/)).toBeInTheDocument();
  });

  it("asks before ending", () => {
    const { actions } = show({ view: { messages: [said({})], status: "open" } });
    fireEvent.click(screen.getByRole("button", { name: es.end }));
    fireEvent.click(screen.getByRole("button", { name: es.endNo }));
    expect(actions.end).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: es.end }));
    fireEvent.click(screen.getByRole("button", { name: es.endYes }));
    expect(actions.end).toHaveBeenCalledOnce();
  });

  it("verifies their email with the code they receive", async () => {
    const verification = {
      request: vi.fn(async () => {}),
      confirm: vi.fn(async () => {}),
      leave: vi.fn(),
    };
    // Even before the form: whoever has a chat elsewhere doesn't fill it in.
    show({ settings: { fields: [{ name: "name", required: true }] }, verification });
    const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
    const type = (label: string, value: string) =>
      fireEvent.change(screen.getByLabelText(label), { target: { value } });

    press(es.verify);
    expect(screen.queryByLabelText(es.name)).toBeNull();
    press(es.back);
    press(es.verify);
    type(es.email, "ana");
    press(es.codeSend); // The browser says it isn't an address.
    expect(verification.request).not.toHaveBeenCalled();

    type(es.email, "ana@example.com");
    verification.request.mockRejectedValueOnce(new ChatError(429, "too_many_requests"));
    press(es.codeSend);
    expect(await screen.findByText(es.codeTooMany)).toBeInTheDocument();
    press(es.codeSend);
    expect(await screen.findByRole("status")).toHaveTextContent("ana@example.com");
    expect(verification.request).toHaveBeenLastCalledWith("ana@example.com", "es");

    type(es.code, "00 000");
    expect(screen.getByLabelText(es.code)).toHaveValue("00000");
    expect(verification.confirm).not.toHaveBeenCalled();
    verification.confirm.mockRejectedValueOnce(new ChatError(422, "wrong_code"));
    type(es.code, "000000"); // Whole: it goes by itself.
    expect(await screen.findByText(es.codeWrong)).toBeInTheDocument();
    // The slots empty, to write it again, and what happened stays said.
    await waitFor(() => expect(screen.getByLabelText(es.code)).toHaveValue(""));
    expect(screen.getByText(es.codeWrong)).toBeInTheDocument();
    press(es.codeAgain); // What they wrote is still there, to correct it.
    expect(screen.getByLabelText(es.email)).toHaveValue("ana@example.com");
    expect(screen.queryByText(es.codeWrong)).toBeNull();
    press(es.codeSend);
    await screen.findByLabelText(es.code);
    type(es.code, "1 2 3\t4 5 6 "); // As it is copied from the mail.
    press(es.codeConfirm); // Whoever presses it anyway doesn't send it twice.
    expect(await screen.findByLabelText(es.write)).toBeInTheDocument();
    expect(verification.confirm).toHaveBeenLastCalledWith("123456");
    expect(verification.confirm).toHaveBeenCalledTimes(2);
  });

  it("offers Google first where it can, and the code as the other way", async () => {
    const google = vi.fn(async () => true);
    const verification = { request: vi.fn(), confirm: vi.fn(), leave: vi.fn(), google };
    const { unmount } = show({ verification });
    google.mockRejectedValueOnce(new ChatError(0, "popup_blocked"));
    fireEvent.click(screen.getByRole("button", { name: es.google }));
    expect(await screen.findByRole("alert")).toHaveTextContent(es.googleBlocked);
    fireEvent.click(screen.getByRole("button", { name: es.verify }));
    expect(screen.getByLabelText(es.email)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: es.google }));
    // Verified: back to writing.
    expect(await screen.findByRole("textbox", { name: es.write })).toBeInTheDocument();
    unmount();

    // In the form too, unless the business needs what Google doesn't know.
    const { unmount: gone } = show({ verification, settings: { fields: [{ name: "email", required: true }] } });
    expect(screen.getAllByRole("button", { name: es.google })).toHaveLength(1);
    gone();
    // What may be left empty isn't asked when Google can give it.
    const { unmount: bye } = show({ verification, settings: { fields: [{ name: "email", required: false }] } });
    expect(screen.queryByText(es.formTitle)).toBeNull();
    bye();
    show({ verification, settings: { fields: [{ name: "phone_number", required: true }] } });
    expect(screen.queryByRole("button", { name: es.google })).toBeNull();
  });

  it("doesn't ask again for the email they gave at the start", () => {
    const verification = { request: vi.fn(), confirm: vi.fn(), leave: vi.fn() };
    show({ settings: { fields: [{ name: "email", required: true }] }, verification });
    fireEvent.change(screen.getByLabelText(es.email), { target: { value: "ana@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: es.start }));
    fireEvent.click(screen.getByRole("button", { name: es.verify }));
    expect(screen.getByLabelText(es.email)).toHaveValue("ana@example.com");
  });

  it("says they are verified, and asks before letting them leave", () => {
    const verification = { request: vi.fn(), confirm: vi.fn(), leave: vi.fn() };
    show({ view: { visitor: "returning", verified: true }, verification });
    expect(screen.getByText(new RegExp(es.verified))).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: es.verify })).toBeNull();
    const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
    press(es.leave);
    expect(screen.getByRole("alert")).toHaveTextContent(es.leaveConfirm);
    press(es.leaveNo);
    expect(verification.leave).not.toHaveBeenCalled();
    press(es.leave);
    press(es.leave);
    expect(verification.leave).toHaveBeenCalledOnce();
  });

  it("closes with Escape", () => {
    const { actions } = show();
    fireEvent.keyDown(box(), { key: "Escape" });
    expect(actions.close).toHaveBeenCalledOnce();
  });
});
