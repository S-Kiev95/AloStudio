import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

const create = vi.hoisted(() => vi.fn(async () => ({})));
vi.mock("@/lib/api/instagram", () => ({
  useInstagramInboxes: () => ({ data: [{ id: 3, name: "Mi Instagram" }] }),
}));
vi.mock("@/lib/api/instagram-posts", () => ({
  useCreatePost: () => ({ mutateAsync: create, isPending: false }),
  useProducts: () => ({ data: [] }),
}));

import { PostComposer } from "./post-composer";

it("con «Programar» marcado y sin fecha avisa en vez de publicar ya", async () => {
  const { container } = render(<PostComposer accountId="1" />);
  const type = (selector: string, value: string) =>
    fireEvent.change(container.querySelector(selector)!, { target: { value } });
  type("#c-inbox", "3");
  type("#c-img", "https://cdn.example.com/a.jpg");
  fireEvent.click(screen.getByRole("checkbox"));
  const buttons = screen.getAllByRole("button");
  const submit = buttons[buttons.length - 1];

  fireEvent.click(submit);
  expect(await screen.findByRole("alert")).toHaveTextContent("Indicá una fecha y hora válidas");
  expect(create).not.toHaveBeenCalled();

  type('input[type="datetime-local"]', "2030-05-10T18:00");
  fireEvent.click(submit);
  await waitFor(() =>
    expect(create).toHaveBeenCalledWith(
      expect.objectContaining({ scheduled_for: new Date("2030-05-10T18:00").toISOString() }),
    ),
  );
});
