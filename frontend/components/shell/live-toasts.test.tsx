import { beforeEach, describe, expect, it } from "vitest";

import { CHANNEL_ICON, pushLiveToast, useLiveToasts } from "./live-toasts";

const toast = (id: string) => ({ id, inboxId: 1, title: id, description: "", href: null });

describe("live toasts", () => {
  beforeEach(() => useLiveToasts.setState({ toasts: [] }));

  it("shows the same thing once", () => {
    pushLiveToast(toast("message-1"));
    pushLiveToast(toast("message-1"));
    expect(useLiveToasts.getState().toasts).toHaveLength(1);
  });

  it("keeps the three newest", () => {
    for (const id of ["a", "b", "c", "d"]) pushLiveToast(toast(id));
    expect(useLiveToasts.getState().toasts.map((t) => t.id)).toEqual(["b", "c", "d"]);
  });

  it("knows the networks", () => {
    for (const channel of ["Channel::Whatsapp", "Channel::Instagram", "Channel::FacebookPage", "Channel::Telegram", "Channel::Email", "Channel::WebWidget"]) {
      expect(CHANNEL_ICON[channel]).toBeDefined();
    }
  });
});
