import { fireEvent, screen, waitFor } from "@testing-library/react";

/** Open the `<Listbox>` named ``name`` and pick the option whose value is
 *  ``value`` (what `fireEvent.change` did on a native `<select>`). */
export async function chooseListboxOption(name: string | RegExp, value: string): Promise<void> {
  fireEvent.click(await screen.findByRole("combobox", { name }));
  const option = await waitFor(() => {
    const el = document.querySelector<HTMLElement>(
      `[role="option"][data-value="${CSS.escape(value)}"]`,
    );
    if (!el) throw new Error(`No option with value "${value}" in "${String(name)}"`);
    return el;
  });
  fireEvent.click(option);
}

/** The ``[label, value]`` pairs a `<Listbox>` offers, opening it first. */
export async function listboxOptions(name: string | RegExp): Promise<[string, string][]> {
  fireEvent.click(await screen.findByRole("combobox", { name }));
  const options = await screen.findAllByRole("option");
  return options.map((o) => [o.textContent ?? "", o.getAttribute("data-value") ?? ""]);
}
