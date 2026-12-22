import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MicrophoneBlocked, placeCall } from "@/components/calls/call-audio";
import { es } from "@/lib/i18n/web-chat/es";
import { ChatError, type ChatMessage } from "@/lib/web-chat/api";
import type { ChatView } from "@/lib/web-chat/chat";
import type { ChatSettings } from "@/lib/web-chat/settings";

import { ChatWindow } from "./chat-window";

vi.mock("@/components/calls/call-audio", async (original) => ({
  ...(await original<typeof import("@/components/calls/call-audio")>()),
  placeCall: vi.fn(),
}));

const SETTINGS = {
  title: "Florería Rosa",
  color: "#7a1f4b",
  greeting: "",
  ai: true,
  voice_seconds: 180,
  fields: [],
  attachments: true,
  end_conversation: true,
  theme: "light",
} as unknown as ChatSettings;

const VERIFIED: ChatView = {
  open: true,
  visitor: "returning",
  verified: true,
  loading: false,
  messages: [],
  pending: [],
  status: "pending",
  hasOlder: false,
  typing: null,
};

const callMessage = (status: string, seconds: number | null): ChatMessage => ({
  id: 9,
  content: "",
  message_type: 0,
  created_at: Math.floor(Date.now() / 1000),
  sender: null,
  attachments: [],
  call: { status, seconds },
});

const line = {
  offerSdp: "offer",
  applyAnswer: vi.fn(async () => {}),
  waitConnected: vi.fn(async () => true),
  startSending: vi.fn(),
  setMuted: vi.fn(),
  levels: vi.fn(() => ({ mine: 0, theirs: 0 })),
  onLost: vi.fn(),
  close: vi.fn(),
};
const voice = {
  start: vi.fn(async () => ({ sdp_answer: "answer", seconds: 65, message_id: 9 })),
  end: vi.fn(),
  rate: vi.fn(),
};

function window_(view: Partial<ChatView> = {}, settings: Partial<ChatSettings> = {}) {
  return (
    <ChatWindow
      settings={{ ...SETTINGS, ...settings }}
      text={es}
      locale="es"
      view={{ ...VERIFIED, ...view }}
      actions={{
        send: vi.fn(),
        introduce: vi.fn(),
        retry: vi.fn(),
        discard: vi.fn(),
        older: vi.fn(async () => {}),
        end: vi.fn(async () => {}),
        verification: { request: vi.fn(), confirm: vi.fn(), leave: vi.fn() },
        voice,
      }}
    />
  );
}

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const talk = () => {
  press(es.talk);
  press(es.voiceStart);
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(placeCall).mockResolvedValue(line);
  line.levels.mockReturnValue({ mine: 0, theirs: 0 });
  Element.prototype.scrollTo = vi.fn() as never; // Not in jsdom.
  window.matchMedia = vi.fn(() => ({ matches: false })) as never;
});

describe("hablar con la IA desde el chat", () => {
  it("connects, counts down and hangs up when the visitor does", async () => {
    render(window_());
    talk();
    expect(screen.getByText(es.voiceConnecting)).toBeInTheDocument();
    await screen.findByText(es.voiceOn);
    expect(voice.start).toHaveBeenCalledWith("offer");
    expect(line.applyAnswer).toHaveBeenCalledWith("answer");
    expect(line.startSending).toHaveBeenCalled();
    expect(screen.getByRole("timer")).toHaveTextContent("1:05");

    fireEvent.click(screen.getByRole("button", { name: es.mute }));
    expect(line.setMuted).toHaveBeenCalledWith(true);

    fireEvent.click(screen.getByRole("button", { name: es.hangUp }));
    expect(line.close).toHaveBeenCalled();
    expect(voice.end).toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: es.write })).toBeInTheDocument();
  });

  it("goes back to writing when the AI hangs up or the window closes", async () => {
    const { rerender } = render(window_());
    talk();
    await screen.findByText(es.voiceOn);
    rerender(window_({ messages: [callMessage("completed", 42)] }));
    await screen.findByRole("textbox", { name: es.write });
    expect(screen.getByText(`${es.call} · 0:42`)).toBeInTheDocument();

    talk();
    await waitFor(() => expect(placeCall).toHaveBeenCalledTimes(2));
    rerender(window_({ open: false }));
    await screen.findByRole("textbox", { name: es.write });
  });

  it("asks how it went once they heard the AI, and keeps the answer", async () => {
    line.levels.mockReturnValue({ mine: 0, theirs: 0.5 });
    render(window_());
    talk();
    await screen.findByText(es.speaking);
    press(es.hangUp);
    expect(screen.getByRole("heading", { name: es.rateTitle })).toHaveFocus();
    expect(screen.queryByRole("textbox")).toBeNull();

    fireEvent.click(screen.getByRole("radio", { name: `4/5: ${es.rate4}` }), { detail: 0 });
    expect(screen.getByRole("radio", { name: `4/5: ${es.rate4}` })).toBeChecked();
    // Even if they leave without anything else.
    await waitFor(() => expect(voice.rate).toHaveBeenCalledWith(9, 4, undefined));

    fireEvent.keyDown(screen.getByRole("radiogroup"), { key: "ArrowLeft" });
    fireEvent.change(screen.getByRole("textbox", { name: es.rateComment }), {
      target: { value: " Tardó un poco " },
    });
    press(es.send);
    expect(voice.rate).toHaveBeenLastCalledWith(9, 3, "Tardó un poco");
    expect(screen.getByRole("textbox", { name: es.write })).toBeInTheDocument();
  });

  it("lets them skip the rating", async () => {
    line.levels.mockReturnValue({ mine: 0, theirs: 0.5 });
    const { rerender } = render(window_());
    talk();
    await screen.findByText(es.speaking);
    rerender(window_({ messages: [callMessage("completed", 42)] }));
    fireEvent.click(await screen.findByRole("button", { name: es.rateSkip }));
    expect(voice.rate).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: es.write })).toBeInTheDocument();
  });

  it("says the call was cut off, and calls again", async () => {
    const { rerender } = render(window_());
    talk();
    await screen.findByText(es.voiceOn);
    rerender(window_({ messages: [callMessage("failed", 16)] }));
    expect(await screen.findByRole("alert")).toHaveTextContent(es.voiceCut);
    voice.start.mockResolvedValueOnce({ sdp_answer: "answer", seconds: 49, message_id: 10 });
    press(es.retry);
    await screen.findByText(es.voiceOn);
    expect(placeCall).toHaveBeenCalledTimes(2);
  });

  it.each([
    [new ChatError(429, "no_minutes"), es.voiceNoMinutes],
    [new ChatError(409, "with_a_person"), es.voiceWithPerson],
    [new ChatError(503, "voice_busy"), es.voiceBusy],
  ])("says why it can't be (%s)", async (error, said) => {
    voice.start.mockRejectedValueOnce(error);
    render(window_());
    talk();
    expect(await screen.findByRole("alert")).toHaveTextContent(said);
  });

  it("says how to allow the microphone, and tries again", async () => {
    vi.mocked(placeCall)
      .mockRejectedValueOnce(new MicrophoneBlocked())
      .mockRejectedValueOnce(new MicrophoneBlocked(true));
    render(window_());
    talk();
    expect(await screen.findByRole("alert")).toHaveTextContent(es.micBlocked);
    press(es.retry);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(es.micMissing));
    expect(voice.start).not.toHaveBeenCalled();
    expect(voice.end).not.toHaveBeenCalled();
    press(es.retry);
    await screen.findByText(es.voiceOn);
  });

  it("asks to verify the email first, and then goes on to the call", async () => {
    render(window_({ verified: false }));
    press(es.talk);
    expect(screen.getByRole("status")).toHaveTextContent(es.voiceVerify);
    fireEvent.change(screen.getByLabelText(es.email), { target: { value: "ana@example.com" } });
    press(es.codeSend);
    fireEvent.change(await screen.findByLabelText(es.code), { target: { value: "123456" } });
    press(es.codeConfirm);
    expect(await screen.findByRole("button", { name: es.voiceStart })).toBeInTheDocument();
    // The microphone, only when they say so.
    expect(placeCall).not.toHaveBeenCalled();
  });

  it("moves next to the writing once the conversation has started", () => {
    const { rerender } = render(window_({ verified: false }));
    expect(screen.getByRole("button", { name: es.talk })).toHaveAccessibleDescription(
      `${es.voiceFor.replace("{minutes}", "3")} ${es.voiceFirst}`,
    );
    rerender(window_({ verified: false, messages: [callMessage("completed", 42)] }));
    expect(screen.getByRole("button", { name: es.talk })).not.toHaveAccessibleDescription(
      new RegExp(es.voiceFirst),
    );
    expect(screen.getByRole("button", { name: es.verify })).toBeInTheDocument();
  });

  it("is not offered when it is off or a person has the chat", () => {
    const { rerender } = render(window_({}, { voice_seconds: 0 }));
    expect(screen.queryByRole("button", { name: es.talk })).toBeNull();
    rerender(window_({ status: "open" }));
    expect(screen.queryByRole("button", { name: es.talk })).toBeNull();
    rerender(window_({ loading: true, verified: false }));
    expect(screen.queryByRole("button", { name: es.talk })).toBeNull();
  });
});
