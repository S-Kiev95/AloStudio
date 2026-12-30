/** Flows, and the account that has them, for the screens' tests. */
import { http, HttpResponse } from "msw";

import type {
  Flow,
  FlowGraph,
  FlowLimits,
  FlowMessage,
  FlowNetwork,
  FlowBlock,
  MessageBlock,
  StartBlock,
} from "@/lib/api/flows";

const place = { x: 0, y: 0 };

export function message(id: string, data: Partial<FlowMessage> = {}, at = place): MessageBlock {
  return { id, kind: "message", ...at, data: { text: id, image: "", buttons: [], options: [], ...data } };
}

export const start: StartBlock = {
  id: "start",
  kind: "start",
  ...place,
  data: { on: "keyword", words: ["hola"], post: "", public_replies: [] },
};

/** `lines`: "from.port>to". */
export function graph(nodes: FlowBlock[], ...lines: string[]): FlowGraph {
  return {
    nodes: [start, ...nodes],
    edges: lines.map((line) => {
      const [, from, port, to] = line.match(/^(\w+)\.(\w+)>(\w+)$/) ?? [];
      return { from: from!, port: port!, to: to! };
    }),
    notice: false,
    locale: "es",
  };
}

/** As the server says them. */
export const LIMITS: Record<FlowNetwork, FlowLimits> = {
  whatsapp: {
    text: 4096,
    text_with_image: 1024,
    text_with_options: 1024,
    text_with_buttons: 1024,
    buttons: 3,
    button_title: 20,
    options: 10,
    option_title: 24,
    links_mix: false,
    options_with_image: false,
    notice_room: 40,
    wait: 1380,
  },
  instagram: {
    text: 1000,
    text_with_image: 1000,
    text_with_options: 1000,
    text_with_buttons: 640,
    buttons: 3,
    button_title: 20,
    options: 13,
    option_title: 20,
    links_mix: true,
    options_with_image: true,
    notice_room: 40,
    wait: 1380,
  },
};

export function testFlow(network: FlowNetwork, changes: Partial<Flow> = {}): Flow {
  return {
    id: 5,
    name: "Bienvenida",
    status: "draft",
    inbox_id: network === "whatsapp" ? 2 : 3,
    version: null,
    changed: true,
    start: null,
    started: 0,
    answered: 0,
    created_at: "2026-12-30T12:00:00Z",
    updated_at: "2026-12-30T12:00:00Z",
    draft: graph([]),
    tag: "t1",
    to_fix: [],
    network,
    limits: LIMITS[network],
    ...changes,
  };
}

const API = "*/api/v1/accounts/1";

/** Account 1: a channel of each network, one that has no flows, and what a
 *  block can pick. */
export const accountHandlers = [
  http.get(`${API}/inboxes`, () =>
    HttpResponse.json({
      payload: [
        { id: 2, name: "WhatsApp Uno", channel_type: "Channel::Whatsapp" },
        { id: 3, name: "@tienda", channel_type: "Channel::Instagram" },
        { id: 4, name: "La web", channel_type: "Channel::WebWidget" },
      ],
    }),
  ),
  http.get(`${API}/labels`, () => HttpResponse.json({ payload: [{ id: 1, title: "mayorista" }] })),
  http.get(`${API}/lifecycle/settings`, () =>
    HttpResponse.json({ enabled: true, stages: [{ key: "new", name: "Nuevo", emoji: "🌱" }] }),
  ),
  http.get(`${API}/agents`, () => HttpResponse.json([{ id: 9, name: "Ana Pérez" }])),
  http.get(`${API}/teams`, () => HttpResponse.json([])),
  http.get(`${API}/raffles/media`, () =>
    HttpResponse.json({
      payload: [{ id: "179", caption: "Pan de campo", permalink: null, image_url: null }],
    }),
  ),
];
