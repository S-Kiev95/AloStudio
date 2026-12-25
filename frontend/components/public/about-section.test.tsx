import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { LANDING } from "@/lib/i18n/landing";

import { AboutSection } from "./about-section";

// Records whether the cards' code (and three.js with it) was downloaded.
const { cardsLoaded } = vi.hoisted(() => ({ cardsLoaded: vi.fn() }));
vi.mock("@/components/public/lanyard", () => {
  cardsLoaded();
  return { Lanyard: () => <canvas data-testid="tarjeta" /> };
});

it("baja las tarjetas en 3D cuando les toca, no junto con la página", async () => {
  performance.mark("first-contentful-paint");
  render(<AboutSection text={LANDING.es.about} titleClassName="" />);

  expect(cardsLoaded).not.toHaveBeenCalled();
  expect(await screen.findAllByTestId("tarjeta")).toHaveLength(3);
});
