import { fireEvent, render, screen, within } from "@testing-library/react";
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

function message(overrides: Partial<Message>): Message {
  return {
    id: 9,
    content: null,
    message_type: 0,
    content_type: "text",
    status: "sent",
    created_at: 1_764_500_000,
    private: false,
    ...overrides,
  };
}

const FILE_URL = "/api/backend/api/v1/accounts/1/attachments/5";

describe("MessageBubble — cada tipo de mensaje", () => {
  it("un video muestra su cuadro y se reproduce en una ventana", () => {
    render(
      <MessageBubble
        message={message({ attachments: [{ id: 1, file_type: "video", data_url: FILE_URL }] })}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Reproducir video" }));
    const viewer = screen.getByRole("dialog", { name: "Video" });
    expect(viewer.querySelector("video[controls]")).toHaveAttribute("src", FILE_URL);
    expect(within(viewer).getByRole("link", { name: "Descargar adjunto" })).toHaveAttribute(
      "href",
      FILE_URL,
    );
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("un PDF muestra su nombre y se ve en la ventana", () => {
    render(
      <MessageBubble
        message={message({
          attachments: [
            {
              id: 2,
              file_type: "file",
              extension: "pdf",
              fallback_title: "presupuesto.pdf",
              data_url: FILE_URL,
            },
          ],
        })}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Abrir presupuesto.pdf" }));
    const viewer = screen.getByRole("dialog", { name: "presupuesto.pdf" });
    expect(within(viewer).getByTitle("presupuesto.pdf")).toHaveAttribute("src", FILE_URL);
    expect(within(viewer).getByRole("link", { name: "Descargar adjunto" })).toHaveAttribute(
      "download",
      "presupuesto.pdf",
    );
    fireEvent.click(within(viewer).getByRole("button", { name: "Cerrar" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("un archivo sin vista previa ofrece descargarlo", () => {
    render(
      <MessageBubble
        message={message({
          attachments: [
            { id: 3, file_type: "file", fallback_title: "notas.docx", data_url: FILE_URL },
          ],
        })}
      />,
    );
    expect(screen.getByText("docx")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Abrir notas.docx" }));
    const viewer = screen.getByRole("dialog", { name: "notas.docx" });
    expect(within(viewer).getByText(/no tiene vista previa/)).toBeInTheDocument();
    expect(viewer.querySelector("iframe")).toBeNull();
  });

  it("un contacto compartido es una tarjeta con nombre y teléfono, sin repetir el nombre", () => {
    render(
      <MessageBubble
        message={message({
          content: "Ana Pérez",
          attachments: [
            {
              id: 4,
              file_type: "contact",
              fallback_title: "+598 99 111 333",
              meta: { name: "Ana Pérez", firstName: "Ana" },
            },
          ],
        })}
      />,
    );
    expect(screen.getAllByText("Ana Pérez")).toHaveLength(1);
    expect(screen.getByText("+598 99 111 333")).toBeInTheDocument();
  });

  it("las reacciones y la edición se ven en el mensaje", () => {
    render(
      <MessageBubble
        message={message({
          content: "Mañana a las 11",
          content_attributes: { edited: true, reactions: { contact: "👍", business: "❤️" } },
        })}
      />,
    );
    expect(screen.getByRole("img", { name: "Reacciones: 👍 ❤️" })).toBeInTheDocument();
    expect(screen.getByText(/· editado$/)).toBeInTheDocument();
  });

  it("uno que salió a la hora programada lo dice", () => {
    render(
      <MessageBubble
        message={message({
          content: "¿Seguís interesado?",
          message_type: 1,
          content_attributes: { scheduled_message_id: 7 },
        })}
      />,
    );
    expect(screen.getByText(/· programado$/)).toBeInTheDocument();
  });

  it("un mensaje que el panel no puede mostrar lo dice", () => {
    render(<MessageBubble message={message({ content_attributes: { is_unsupported: true } })} />);
    expect(
      screen.getByText("Este mensaje no se puede mostrar acá."),
    ).toBeInTheDocument();
  });

  it("solo emojis se ven grandes; un texto con emojis, normal", () => {
    const { rerender } = render(<MessageBubble message={message({ content: "😂👍🏽" })} />);
    expect(screen.getByText("😂👍🏽")).toHaveClass("text-3xl");
    rerender(<MessageBubble message={message({ content: "Gracias 😂" })} />);
    expect(screen.getByText("Gracias 😂")).not.toHaveClass("text-3xl");
  });

  it("una ubicación abre el mapa en la ventana", () => {
    render(
      <MessageBubble
        message={message({
          attachments: [
            {
              id: 6,
              file_type: "location",
              coordinates_lat: -31.38,
              coordinates_long: -57.96,
              fallback_title: "CTC Salto",
            },
          ],
        })}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Ver ubicación: CTC Salto" }));
    const viewer = screen.getByRole("dialog", { name: "CTC Salto" });
    expect(within(viewer).getByTitle("Mapa")).toBeInTheDocument();
    expect(within(viewer).getByRole("link", { name: /Abrir en Google Maps/ })).toHaveAttribute(
      "href",
      "https://www.google.com/maps?q=-31.38,-57.96",
    );
  });
});
