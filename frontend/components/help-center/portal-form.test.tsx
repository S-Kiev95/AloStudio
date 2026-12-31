import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Portal } from "@/lib/api/portals";

import { PortalForm } from "./portal-form";

// The logo picker sends the file through the uploads helper; stub that.
vi.mock("@/lib/api/uploads", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/uploads")>()),
  uploadAttachment: vi.fn(async () => ({
    external_url: "http://minio:9000/files/accounts/1/uploads/2/logo.png",
    file_type: "image",
  })),
}));

const SAVED: Portal = {
  id: 1,
  account_id: 1,
  name: "Docs",
  slug: "docs",
  custom_domain: null,
  color: null,
  homepage_link: null,
  page_title: null,
  header_text: null,
  logo: "http://minio:9000/files/accounts/1/uploads/1/logo.png",
  logo_url: "/api/backend/api/v1/accounts/1/uploads/blob?url=saved",
  config: {},
  archived: false,
};

describe("PortalForm logo", () => {
  it("shows the saved logo and sends it back as it was", async () => {
    const onSubmit = vi.fn();
    render(<PortalForm accountId="1" initial={SAVED} onSubmit={onSubmit} onCancel={() => {}} />);

    expect(screen.getByAltText("Logo del portal")).toHaveAttribute("src", SAVED.logo_url);

    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ logo: SAVED.logo });
  });

  it("uploads a picked logo and includes its URL in the submit", async () => {
    const onSubmit = vi.fn();
    render(
      <PortalForm accountId="1" onSubmit={onSubmit} onCancel={() => {}} />,
    );

    fireEvent.change(screen.getByLabelText(/Nombre/), {
      target: { value: "Docs" },
    });

    fireEvent.change(screen.getByLabelText("Subir logo"), {
      target: {
        files: [new File(["x"], "logo.png", { type: "image/png" })],
      },
    });

    // The uploaded logo renders as a preview, through the panel: no browser
    // opens the address it is kept under.
    const img = await screen.findByAltText("Logo del portal");
    expect(img.getAttribute("src")).toMatch(
      /^\/api\/backend\/api\/v1\/accounts\/1\/uploads\/blob\?url=http%3A%2F%2Fminio/,
    );

    fireEvent.click(screen.getByRole("button", { name: "Crear portal" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0][0]).toMatchObject({
      name: "Docs",
      logo: "http://minio:9000/files/accounts/1/uploads/2/logo.png",
    });
  });
});
