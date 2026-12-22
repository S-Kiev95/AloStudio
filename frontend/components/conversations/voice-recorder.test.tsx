import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { uploadVoiceNote } from "@/lib/api/uploads";

import { MessageComposer } from "./message-composer";

vi.mock("@/lib/api/uploads", () => ({
  uploadAttachment: vi.fn(),
  uploadVoiceNote: vi.fn(async (_account: string, _blob: Blob, extension: string) => ({
    external_url: `http://store.test/nota.${extension}`,
    file_type: "audio",
    extension,
    meta: { voice: true },
  })),
}));

const track = { stop: vi.fn() };
const getUserMedia = vi.fn();
let sent: Record<string, unknown>[] = [];
let now = 0;

class FakeRecorder {
  state = "inactive";
  mimeType = "audio/webm";
  ondataavailable?: (event: { data: Blob }) => void;
  onstop?: () => void;
  constructor(public stream: MediaStream) {}
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["voz"]) });
    this.onstop?.();
  }
}

const server = setupServer(
  http.get("*/canned_responses", () => HttpResponse.json([])),
  http.post("*/conversations/:id/messages", async ({ request }) => {
    sent.push((await request.json()) as Record<string, unknown>);
    return HttpResponse.json({ id: sent.length });
  }),
);

beforeEach(() => {
  server.listen({ onUnhandledRequest: "bypass" });
  sent = [];
  now = 1000;
  vi.clearAllMocks();
  vi.spyOn(performance, "now").mockImplementation(() => now);
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  getUserMedia.mockResolvedValue({ getTracks: () => [track] });
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
  URL.createObjectURL = vi.fn(() => "blob:nota");
  URL.revokeObjectURL = vi.fn();
});

afterEach(() => {
  cleanup();
  server.close();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const composer = (channel: string, displayId = 1, canReply = true) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MessageComposer accountId="1" displayId={displayId} channel={channel} canReply={canReply} />
  </QueryClientProvider>
);
const RECORD = "Grabar un audio";
const STOP = "Terminar la grabación";
const at = (clientX = 0) => ({ button: 0, isPrimary: true, pointerId: 1, clientX });

/** jsdom has no PointerEvent: the fields go on a plain one. */
function point(type: string, clientX = 0) {
  const button = screen.getByRole("button", { name: new RegExp(`${RECORD}|${STOP}`) });
  const event = new MouseEvent(type, { bubbles: true, button: 0, clientX });
  Object.assign(event, { pointerId: 1, isPrimary: true });
  fireEvent(button, event);
}

async function begin() {
  point("pointerdown", at().clientX);
  await screen.findByRole("button", { name: STOP });
}

describe("recording in the inbox", () => {
  it("records with a tap, lets them hear it, and sends it apart from the text", async () => {
    render(composer("Channel::Whatsapp"));
    await begin();
    point("pointerup"); // At once: a tap, it goes on.
    expect(screen.getByRole("button", { name: STOP })).toBeInTheDocument();
    now += 5000;
    point("pointerdown");
    point("pointerup");
    expect(await screen.findByRole("button", { name: "Quitar Nota de voz" })).toBeInTheDocument();
    expect(screen.getByText("0:05")).toBeInTheDocument();
    expect(track.stop).toHaveBeenCalled();
    expect(vi.mocked(uploadVoiceNote).mock.calls[0][2]).toBe("ogg");
    expect(sent).toEqual([]);

    fireEvent.change(screen.getByLabelText("Respuesta"), { target: { value: "Te mando un audio" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[0].attachments).toEqual([
      { external_url: "http://store.test/nota.ogg", file_type: "audio", extension: "ogg", meta: { voice: true } },
    ]);
    expect(sent[0].content).toBeUndefined();
    expect(sent[1].content).toBe("Te mando un audio");
    expect(sent[1].attachments).toBeUndefined();
  });

  it("held, stops on letting go; slid to the left, throws it away", async () => {
    render(composer("Channel::Instagram"));
    await begin();
    now += 3000;
    point("pointermove", -30);
    point("pointermove", -70);
    expect(await screen.findByRole("button", { name: RECORD })).toBeEnabled();
    point("pointerup", -70);
    expect(uploadVoiceNote).not.toHaveBeenCalled();

    await begin();
    now += 3000;
    point("pointerup");
    fireEvent.click(await screen.findByRole("button", { name: "Quitar Nota de voz" }));
    expect(screen.queryByText("0:03")).toBeNull();
    expect(vi.mocked(uploadVoiceNote).mock.calls[0][2]).toBe("m4a");
  });

  it("works with the keyboard, and Escape throws it away", async () => {
    render(composer("Channel::Whatsapp"));
    fireEvent.click(screen.getByRole("button", { name: RECORD }));
    const stop = await screen.findByRole("button", { name: STOP });
    now += 3000;
    fireEvent.keyDown(stop, { key: "Escape" });
    expect(await screen.findByRole("button", { name: RECORD })).toBeInTheDocument();
    expect(uploadVoiceNote).not.toHaveBeenCalled();
  });

  it("never leaves a recording in another conversation", async () => {
    const { rerender } = render(composer("Channel::Whatsapp", 1));
    await begin();
    now += 3000;
    rerender(composer("Channel::Whatsapp", 2));
    expect(screen.getByRole("button", { name: RECORD })).toBeInTheDocument();
    expect(track.stop).toHaveBeenCalled();
    expect(uploadVoiceNote).not.toHaveBeenCalled();

    // Nor one that was still being converted.
    let ready = () => {};
    vi.mocked(uploadVoiceNote).mockImplementationOnce(
      () => new Promise((resolve) => (ready = () => resolve({ external_url: "u", file_type: "audio", extension: "ogg", meta: { voice: true } }))),
    );
    await begin();
    now += 3000;
    point("pointerup");
    rerender(composer("Channel::Whatsapp", 3));
    await act(async () => ready());
    expect(screen.queryByRole("button", { name: "Quitar Nota de voz" })).toBeNull();
  });

  it("says so when the browser gives no microphone", async () => {
    getUserMedia.mockRejectedValueOnce(new Error("NotAllowedError"));
    render(composer("Channel::Whatsapp"));
    point("pointerdown");
    point("pointerup");
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo usar el micrófono");
    await begin();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("is only where the audio reaches the customer", () => {
    const { rerender } = render(composer("Channel::TwilioSms"));
    expect(screen.queryByRole("button", { name: RECORD })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Nota privada" }));
    expect(screen.getByRole("button", { name: RECORD })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Nota privada" }));
    rerender(composer("Channel::Whatsapp", 1, false));
    expect(screen.queryByRole("button", { name: RECORD })).toBeNull();
  });
});
