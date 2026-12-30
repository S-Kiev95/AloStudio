import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AUTH_COOKIES } from "@/lib/auth/cookies";

const { jar, persist } = vi.hoisted(() => ({
  jar: new Map<string, string>(),
  persist: vi.fn(),
}));
vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => (jar.has(name) ? { value: jar.get(name) } : undefined),
  }),
}));
vi.mock("@/lib/auth/session", () => ({ persistSessionFromResponse: persist }));

import { PUT } from "./route";

const SESSION = { "access-token": "new", client: "c2", uid: "new@example.com", expiry: "9" };

/** The answer the page gets when the backend's brings a session. */
async function change(): Promise<{ upstream: Response; answer: Response }> {
  const upstream = new Response("{}", { headers: { ...SESSION, "x-total": "1" } });
  vi.stubGlobal("fetch", vi.fn(async () => upstream));
  const path = ["api", "v1", "profile", "email"];
  const answer = await PUT(
    new NextRequest(`http://x/api/backend/${path.join("/")}`, { method: "PUT", body: "{}" }),
    { params: Promise.resolve({ path }) },
  );
  return { upstream, answer };
}

function expectNoSession(answer: Response) {
  for (const name of Object.keys(SESSION)) expect(answer.headers.has(name), name).toBe(false);
  expect(answer.headers.get("x-total")).toBe("1");
}

afterEach(() => {
  jar.clear();
  persist.mockClear();
  vi.unstubAllGlobals();
});

describe("the body", () => {
  it("goes to the backend as it arrives, with its length", async () => {
    const send = vi.fn<(url: URL, init: RequestInit) => Promise<Response>>(
      async () => new Response("{}"),
    );
    vi.stubGlobal("fetch", send);
    const req = new NextRequest("http://x/api/backend/uploads", {
      method: "PUT",
      body: "hola",
      headers: { "content-length": "4" },
    });
    const body = req.body;
    await PUT(req, { params: Promise.resolve({ path: ["uploads"] }) });
    const [, init] = send.mock.calls[0];
    expect(init.body).toBeInstanceOf(ReadableStream);
    expect(init.body).toBe(body);
    expect(new Headers(init.headers).get("content-length")).toBe("4");
    // Without both, fetch keeps a copy of the whole body.
    expect(init).toMatchObject({ redirect: "error", window: null });
  });
});

describe("a session in the backend's answer", () => {
  it("replaces the one in the cookies, and never reaches the page", async () => {
    jar.set(AUTH_COOKIES.accessToken, "old");
    jar.set(AUTH_COOKIES.client, "c1");
    jar.set(AUTH_COOKIES.uid, "me@example.com");
    const { upstream, answer } = await change();
    expect(persist).toHaveBeenCalledOnce();
    expect(persist).toHaveBeenCalledWith(upstream, null);
    expectNoSession(answer);
  });

  it("signs nobody in", async () => {
    const { answer } = await change();
    expect(persist).not.toHaveBeenCalled();
    expectNoSession(answer);
  });
});
