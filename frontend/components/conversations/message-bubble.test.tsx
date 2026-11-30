import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Message } from "@/lib/api/conversations";

import { MessageBubble } from "./message-bubble";

function voiceNote(transcribed_text?: string): Message {
  return {
    id: 7,
    content: null,
    message_type: 0,
    content_type: "text",
    status: "sent",
    created_at: 1_764_500_000,
    private: false,
    attachments: [
      {
        id: 3,
        file_type: "audio",
        extension: "oga",
        data_url: "https://files.example.com/nota.oga",
        transcribed_text,
      },
    ],
  };
}

describe("MessageBubble — nota de voz (F8)", () => {
  it("muestra lo que dice la nota debajo del audio cuando ya está transcripta", () => {
    render(<MessageBubble message={voiceNote("quería saber el presupuesto del curso")} />);
    expect(screen.getByRole("button", { name: "Reproducir" })).toBeInTheDocument();
    expect(screen.getByText("Transcripción automática:")).toBeInTheDocument();
    expect(screen.getByText("quería saber el presupuesto del curso")).toBeInTheDocument();
  });

  it("sin transcripción todavía muestra solo el audio", () => {
    render(<MessageBubble message={voiceNote("")} />);
    expect(screen.getByRole("button", { name: "Reproducir" })).toBeInTheDocument();
    expect(screen.queryByText(/Transcripción automática/)).not.toBeInTheDocument();
  });
});
