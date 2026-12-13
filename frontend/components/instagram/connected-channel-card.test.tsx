import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConnectedChannelCard } from "./connected-channel-card";

const settings = vi.hoisted(() => ({ data: { login_type: "instagram", can_delete_media: false } }));
vi.mock("@/lib/api/instagram", () => ({ useChannelSettings: () => settings }));

const inbox = { id: 1, name: "s_kiev995", channel_id: 5 } as never;

describe("Cuenta de Instagram conectada", () => {
  it("dice que está conectada y, con Instagram Login, dónde se borran las publicaciones", () => {
    render(<ConnectedChannelCard accountId="1" inbox={inbox} />);
    expect(screen.getByText("Conectada")).toBeInTheDocument();
    expect(screen.getByText(/se borran desde la app de Instagram/)).toBeInTheDocument();
    expect(screen.queryByText(/Borrado/)).not.toBeInTheDocument();
  });

  it("con Facebook Login no agrega la nota", () => {
    settings.data = { login_type: "facebook", can_delete_media: true };
    render(<ConnectedChannelCard accountId="1" inbox={inbox} />);
    expect(screen.getByText("Facebook Login")).toBeInTheDocument();
    expect(screen.queryByText(/app de Instagram/)).not.toBeInTheDocument();
  });
});
