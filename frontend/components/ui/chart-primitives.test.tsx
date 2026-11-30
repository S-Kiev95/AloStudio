import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  DeltaBadge,
  HorizontalBarList,
  KpiCard,
  UsageMeter,
} from "./chart-primitives";

describe("DeltaBadge", () => {
  it("renders a recessed pill for missing previous period instead of plain text", () => {
    const { container } = render(<DeltaBadge pct={null} />);
    expect(screen.getByText("sin período previo")).toBeInTheDocument();
    expect(container.querySelector(".delta-pill-empty")).not.toBeNull();
  });

  it("renders neutral pill when rounded change is zero", () => {
    const { container } = render(<DeltaBadge pct={0.2} />);
    expect(screen.getByText("sin cambios")).toBeInTheDocument();
    expect(container.querySelector(".delta-pill-neutral")).not.toBeNull();
  });

  it("inverts good/bad semantics when lowerIsBetter is true", () => {
    const { container: good } = render(<DeltaBadge pct={-25} lowerIsBetter />);
    expect(good.querySelector(".delta-pill-good")).toHaveTextContent("25%");

    const { container: bad } = render(<DeltaBadge pct={40} lowerIsBetter />);
    expect(bad.querySelector(".delta-pill-bad")).toHaveTextContent("40%");
  });
});

describe("HorizontalBarList", () => {
  it("marks the highest cobalt bar as peak and opens tooltip on focus/hover", () => {
    const { container } = render(
      <HorizontalBarList
        items={[
          {
            key: "a",
            label: "WhatsApp",
            meta: "30 · 75%",
            percent: 75,
            tooltip: { title: "WhatsApp", detail: "30 · 75%" },
          },
          {
            key: "b",
            label: "Instagram",
            meta: "10 · 25%",
            percent: 25,
            tooltip: { title: "Instagram", detail: "10 · 25%" },
          },
        ]}
      />,
    );

    const bars = container.querySelectorAll("[data-hbar]");
    expect(bars[0]).toHaveAttribute("data-peak", "true");
    expect(bars[1]).not.toHaveAttribute("data-peak");

    const items = screen.getAllByRole("listitem");
    fireEvent.focus(items[1]);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Instagram");
    expect(screen.getByRole("tooltip")).toHaveTextContent("10 · 25%");
    fireEvent.blur(items[1]);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });
});

describe("UsageMeter & KpiCard", () => {
  it("exposes progressbar ARIA attributes, threshold marker, and tone", () => {
    const { container } = render(
      <UsageMeter
        percent={86.4}
        ariaLabel="Tope mensual"
        threshold={80}
        thresholdLabel="Aviso al 80 %"
      />,
    );

    const bar = screen.getByRole("progressbar", { name: "Tope mensual" });
    expect(bar).toHaveAttribute("aria-valuenow", "86");
    expect(container.querySelector("[data-meter-fill]")).toHaveAttribute(
      "data-tone",
      "warn",
    );
    expect(container.querySelector("[title='Aviso al 80 %']")).not.toBeNull();
  });

  it("renders optional rate meter on KpiCard", () => {
    const { container } = render(
      <KpiCard label="Tasa de resolución" value="64%" meterPercent={64} meterTone="ok" />,
    );
    expect(screen.getByText("64%")).toBeInTheDocument();
    expect(container.querySelector("[data-tone='ok']")).not.toBeNull();
  });
});
