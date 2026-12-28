import { describe, expect, it } from "vitest";

import { readJson } from "./read-json";

const post = (body?: BodyInit) => new Request("http://x", { method: "POST", body });

describe("readJson", () => {
  it("reads what a form sends", async () => {
    await expect(readJson(post('{"name":"Muñoz"}'))).resolves.toEqual({ name: "Muñoz" });
  });

  it("rejects what isn't JSON", async () => {
    await expect(readJson(post("hola"))).rejects.toThrow();
    await expect(readJson(post())).rejects.toThrow();
  });

  it("stops reading a long body", async () => {
    let sent = 0;
    const endless = new ReadableStream({
      pull(controller) {
        sent += 1;
        controller.enqueue(new Uint8Array(1024).fill(32));
      },
    });
    const init = { method: "POST", body: endless, duplex: "half" } as RequestInit;
    await expect(readJson(new Request("http://x", init))).rejects.toThrow("too long");
    expect(sent).toBeLessThan(100);
  });
});
