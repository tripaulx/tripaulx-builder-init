import { describe, expect, it } from "vitest";

import { createTripaulxClient } from "../src/core/client";
import { CENTRAL_SESSION_HEADER } from "../src/core/central";
import { ORIGIN, WS_A, fakeServer, happyBackend, workspace } from "./fake-server";

const clientFor = (server = happyBackend()) => ({ server, client: createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch }) });

describe("central API", () => {
  it("keeps the header session in memory and sends it on the next steps", async () => {
    const { server, client } = clientFor();
    const started = await client.central.start("jane@example.com");
    expect(started).toEqual({ kind: "code", ticket: "t1", expiresIn: 600, resendIn: 60 });
    expect(client.central.hasSession()).toBe(false);
    const proven = await client.central.code("t1", "123456");
    expect(proven.workspaces.map((item) => item.id)).toHaveLength(2);
    expect(proven.workspaces[0]).toMatchObject({ id: WS_A, role: "member", url: `${ORIGIN}/w/${WS_A}` });
    await client.central.workspaces();
    const listed = server.to("/api/central/workspaces/")[0]!;
    expect(listed.headers.get(CENTRAL_SESSION_HEADER)).toBe("central-1");
    expect(listed.credentials).toBe("include");
    expect(server.to("/api/central/code/")[0]!.body).toEqual({ ticket: "t1", code: "123456", trust_device: false });
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it("sends no header when the session lives in the cookie", async () => {
    const server = happyBackend().on("POST", "/api/central/code/", {
      body: { expires_in: 43200, workspaces: [workspace(WS_A)] },
    });
    const { client } = clientFor(server);
    await client.central.code("t1", "123456");
    expect(client.central.hasSession()).toBe(true);
    await client.central.enter(WS_A);
    expect(server.to("/api/central/enter/")[0]!.headers.has(CENTRAL_SESSION_HEADER)).toBe(false);
  });

  it("opens the session at once for a trusted browser", async () => {
    const server = happyBackend().on("POST", "/api/central/start/", {
      body: { session: "central-2", expires_in: 100, workspaces: [workspace(WS_A)], trusted_device: true },
    });
    const { client } = clientFor(server);
    const started = await client.central.start("jane@example.com", { deviceToken: "dev-1" });
    expect(started.kind).toBe("session");
    expect(server.to("/api/central/start/")[0]!.body).toEqual({ email: "jane@example.com", device_token: "dev-1" });
    await client.central.workspaces();
    expect(server.to("/api/central/workspaces/")[0]!.headers.get(CENTRAL_SESSION_HEADER)).toBe("central-2");
  });

  it("returns the trusted-browser token of the code step", async () => {
    const server = happyBackend().on("POST", "/api/central/code/", {
      body: { session: "s", expires_in: 1, workspaces: [], device_token: "dev-9", device_token_max_age: 2592000 },
    });
    const { client } = clientFor(server);
    const proven = await client.central.code("t1", "1", { trustDevice: true });
    expect(proven).toMatchObject({ deviceToken: "dev-9", deviceTokenMaxAge: 2592000 });
  });

  it("maps the entry pass and forgets the session on sign-out", async () => {
    const { server, client } = clientFor();
    await client.central.code("t1", "123456");
    expect(await client.central.enter(WS_A)).toEqual({
      entryPass: `pass-${WS_A}`,
      enterUrl: `${ORIGIN}/w/${WS_A}/api/auth/enter/`,
      expiresIn: 60,
    });
    await client.central.forget();
    expect(client.central.hasSession()).toBe(false);
    await client.central.workspaces().catch(() => undefined);
    expect(server.to("/api/central/workspaces/")[0]!.headers.has(CENTRAL_SESSION_HEADER)).toBe(false);
  });

  it("forgets a session the server says expired", async () => {
    const server = happyBackend().on("GET", "/api/central/workspaces/", {
      status: 401,
      body: { detail: "Your session expired.", code: "session_expired" },
    });
    const { client } = clientFor(server);
    await client.central.code("t1", "123456");
    await expect(client.central.workspaces()).rejects.toMatchObject({ code: "session_expired" });
    expect(client.central.hasSession()).toBe(false);
  });

  it("posts passkey options and assertions for one workspace", async () => {
    const server = happyBackend()
      .on("POST", "/api/central/passkey/options/", { body: { options: { challenge: "AQID" }, expires_in: 300 } })
      .on("POST", "/api/central/passkey/verify/", { body: { workspaces: [workspace(WS_A, { unlocked: true })] } });
    const { client } = clientFor(server);
    expect(await client.central.passkeyOptions(WS_A)).toEqual({ options: { challenge: "AQID" }, expiresIn: 300 });
    const listed = await client.central.passkeyVerify(WS_A, { id: "cred" });
    expect(listed[0]!.unlocked).toBe(true);
    expect(server.to("/api/central/passkey/verify/")[0]!.body).toEqual({ workspace: WS_A, credential: { id: "cred" } });
  });

  it("reads the auth config in camelCase", async () => {
    const server = fakeServer().on("GET", "/api/auth/config/", {
      body: { workspace_routing: "path", workspace_url_template: `${ORIGIN}/w/{id}`, refresh_cookie: true, mfa_policy: "always" },
    });
    const config = await createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch }).config();
    expect(config).toMatchObject({ workspaceRouting: "path", refreshCookie: true, mfaPolicy: "always" });
    expect(config.centralSessionCookie).toBeUndefined();
  });
});
