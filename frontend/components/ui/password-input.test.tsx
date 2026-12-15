import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { I18nProvider } from "@/lib/i18n/provider";
import { messagesFor } from "@/lib/i18n/dictionaries";

import { PasswordInput } from "./password-input";

function renderField() {
  render(
    <I18nProvider locale="es" messages={messagesFor("es")}>
      <label htmlFor="pw">Contraseña</label>
      <PasswordInput id="pw" defaultValue="Secreta#1" />
    </I18nProvider>,
  );
  return screen.getByLabelText("Contraseña") as HTMLInputElement;
}

describe("PasswordInput", () => {
  it("oculta lo escrito y el ojo lo muestra y lo vuelve a ocultar", () => {
    const field = renderField();
    expect(field).toHaveAttribute("type", "password");

    const show = screen.getByRole("button", { name: "Mostrar contraseña" });
    expect(show).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(show);
    expect(field).toHaveAttribute("type", "text");
    expect(field.value).toBe("Secreta#1");

    const hide = screen.getByRole("button", { name: "Ocultar contraseña" });
    expect(hide).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(hide);
    expect(field).toHaveAttribute("type", "password");
  });

  it("el ojo no envía el formulario", () => {
    let submitted = false;
    render(
      <I18nProvider locale="es" messages={messagesFor("es")}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitted = true;
          }}
        >
          <PasswordInput aria-label="Contraseña" />
        </form>
      </I18nProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Mostrar contraseña" }));
    expect(submitted).toBe(false);
  });
});
