import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/lib/i18n/provider";

import { ErrorState } from "./error-state";

describe("ErrorState", () => {
  it("renders alert message and calls onRetry when clicking Reintentar", () => {
    const onRetry = vi.fn();
    render(
      <ErrorState
        message="No se pudieron cargar las métricas."
        onRetry={onRetry}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "No se pudieron cargar las métricas.",
    );
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("translates the retry label with I18nProvider", () => {
    const onRetry = vi.fn();
    render(
      <I18nProvider locale="en">
        <ErrorState message="Could not load data." onRetry={onRetry} compact />
      </I18nProvider>,
    );

    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("without onRetry asks again only for what failed", async () => {
    const good = vi.fn().mockResolvedValue("ok");
    const bad = vi.fn().mockRejectedValueOnce(new Error("500")).mockResolvedValue("listo");
    function View() {
      useQuery({ queryKey: ["good"], queryFn: good });
      const q = useQuery({ queryKey: ["bad"], queryFn: bad });
      if (q.isError) return <ErrorState bare message="No cargó" />;
      return <p>{q.data ?? "…"}</p>;
    }
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <View />
      </QueryClientProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Reintentar" }));
    expect(await screen.findByText("listo")).toBeInTheDocument();
    expect(good).toHaveBeenCalledTimes(1);
    expect(bad).toHaveBeenCalledTimes(2);
  });
});
