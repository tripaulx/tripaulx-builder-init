/** A tiny in-memory backend: routes by method and path, records every call. */

import type { FetchLike } from "../src/core/http";

export interface Call {
  method: string;
  url: string;
  path: string;
  body: unknown;
  headers: Headers;
  credentials: RequestCredentials | undefined;
}

export interface Reply {
  status?: number;
  body?: unknown;
  headers?: Record<string, string>;
}

type Handler = Reply | ((call: Call) => Reply | Promise<Reply>);

export const ORIGIN = "https://app.example.com";
export const WS_A = "11111111-1111-4111-8111-111111111111";
export const WS_B = "22222222-2222-4222-8222-222222222222";

export function fakeServer() {
  const routes = new Map<string, Handler[]>();
  const calls: Call[] = [];

  const fetch: FetchLike = async (input, init = {}) => {
    const url = new URL(input, ORIGIN);
    const method = (init.method ?? "GET").toUpperCase();
    const text = typeof init.body === "string" ? init.body : undefined;
    const call: Call = {
      method,
      url: url.toString(),
      path: url.pathname,
      body: text ? JSON.parse(text) : undefined,
      headers: new Headers(init.headers),
      credentials: init.credentials,
    };
    calls.push(call);
    const queue = routes.get(`${method} ${url.pathname}`);
    if (!queue || queue.length === 0) return new Response(JSON.stringify({ detail: "Not found." }), { status: 404 });
    const handler = queue.length > 1 ? queue.shift()! : queue[0]!;
    const reply = typeof handler === "function" ? await handler(call) : handler;
    const status = reply.status ?? 200;
    const payload = reply.body === undefined || status === 204 ? null : JSON.stringify(reply.body);
    return new Response(payload, { status, headers: { "Content-Type": "application/json", ...reply.headers } });
  };

  return {
    fetch,
    calls,
    /** Answer `method path` with these replies in order; the last one repeats. */
    on(method: string, path: string, ...replies: Handler[]) {
      routes.set(`${method.toUpperCase()} ${path}`, replies);
      return this;
    },
    to(path: string): Call[] {
      return calls.filter((call) => call.path === path);
    },
  };
}

export type FakeServer = ReturnType<typeof fakeServer>;

export const workspace = (id: string, extra: Record<string, unknown> = {}) => ({
  id,
  name: id === WS_A ? "Acme" : "Beta",
  url: `${ORIGIN}/w/${id}`,
  unlocked: false,
  passkey: false,
  role: "member",
  ...extra,
});

export const user = { id: "u1", email: "jane@example.com", role: "member" };

/** Routes of a happy central login and of both workspaces. */
export function happyBackend(server = fakeServer()): FakeServer {
  server
    .on("POST", "/api/central/start/", { body: { ticket: "t1", expires_in: 600, resend_in: 60 } })
    .on("POST", "/api/central/code/", {
      body: { session: "central-1", expires_in: 43200, workspaces: [workspace(WS_A), workspace(WS_B)] },
    })
    .on("GET", "/api/central/workspaces/", { body: { workspaces: [workspace(WS_A), workspace(WS_B)] } })
    .on("POST", "/api/central/forget/", { status: 204 });
  for (const id of [WS_A, WS_B]) {
    server
      .on("POST", "/api/central/enter/", (call) => {
        const target = (call.body as { workspace: string }).workspace;
        return { body: { entry_pass: `pass-${target}`, enter_url: `${ORIGIN}/w/${target}/api/auth/enter/`, expires_in: 60 } };
      })
      .on("POST", `/w/${id}/api/auth/enter/`, { body: { access: `access-${id}`, user } })
      .on("POST", `/w/${id}/api/auth/token/refresh/`, { body: { access: `access-${id}-2` } })
      .on("POST", `/w/${id}/api/auth/logout/`, { status: 204 })
      .on("GET", `/w/${id}/api/auth/me/`, { body: user });
  }
  return server;
}
