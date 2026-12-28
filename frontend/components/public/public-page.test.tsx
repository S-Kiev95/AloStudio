import { act, render, screen } from "@testing-library/react";
import { Suspense } from "react";
import { expect, it, vi } from "vitest";

it("espera a que llegue la página entera para activarse", async () => {
  const state = vi.spyOn(document, "readyState", "get").mockReturnValue("loading");
  const { PublicPage } = await import("./public-page");
  await act(async () => {
    render(
      <Suspense>
        <PublicPage>Precios</PublicPage>
      </Suspense>,
    );
  });
  expect(screen.queryByText("Precios")).not.toBeInTheDocument();

  state.mockReturnValue("interactive");
  await act(async () => {
    document.dispatchEvent(new Event("DOMContentLoaded"));
  });
  expect(screen.getByText("Precios")).toBeInTheDocument();
});
