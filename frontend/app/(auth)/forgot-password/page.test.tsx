import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import ForgotPasswordPage from "./page";

afterEach(() => vi.unstubAllGlobals());

it("says when it was asked for too many times", async () => {
  const answers = [
    Response.json({ code: "too_many_requests" }, { status: 429 }),
    Response.json({ message: "You will receive an email" }),
  ];
  vi.stubGlobal("fetch", vi.fn(async () => answers.shift()));
  render(<ForgotPasswordPage />);
  fireEvent.change(screen.getByLabelText(/Email/), {
    target: { value: "ana@example.com" },
  });
  const send = screen.getByRole("button", { name: /Enviar/ });

  fireEvent.click(send);
  expect(await screen.findByRole("alert")).toHaveTextContent("Se pidió demasiadas veces");
  expect(screen.queryByRole("status")).toBeNull();

  fireEvent.click(send);
  expect(await screen.findByRole("status")).toHaveTextContent("vas a recibir instrucciones");
});
