import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, beforeAll, expect, it } from "vitest";

import type { InstagramPost } from "@/lib/api/instagram-posts";

import { PostList } from "./post-list";

const POSTS: InstagramPost[] = Array.from({ length: 26 }, (_, i) => ({
  id: 26 - i,
  inbox_id: 1,
  channel_instagram_id: 1,
  state: i === 25 ? "failed" : "published",
  media_type: "IMAGE",
  caption: `Post ${26 - i}`,
  source: {},
  ig_media_id: null,
  ig_permalink: null,
  error_code: null,
  error_message: null,
  scheduled_for: null,
  published_at: "2026-12-01T12:00:00Z",
  created_at: 1764590400,
}));

// Like the API: 25 at a time, newest first.
const server = setupServer(
  http.get("*/instagram_posts", ({ request }) => {
    const query = new URL(request.url).searchParams;
    const page = Number(query.get("page"));
    const state = query.get("state");
    return HttpResponse.json(
      POSTS.filter((p) => !state || p.state === state).slice((page - 1) * 25, page * 25),
    );
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterAll(() => server.close());

it("pasa de página para ver lo anterior y vuelve a la primera al filtrar", async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PostList accountId="1" />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Post 26")).toBeInTheDocument();
  expect(screen.queryByText("Post 1")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  expect(await screen.findByText("Post 1")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Siguiente" })).toBeDisabled();

  fireEvent.click(screen.getByRole("button", { name: "Fallidas" }));
  expect(await screen.findByText("Post 1")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Anterior" })).toBeNull();
});
