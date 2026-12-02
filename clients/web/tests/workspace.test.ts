import { describe, expect, it } from "vitest";

import { createTripaulxClient } from "../src/core/client";
import { ORIGIN, WS_A, WS_B, happyBackend, user } from "./fake-server";

const setup = (server = happyBackend()) => ({ server, client: createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch }) });
const enterUrl = (id: string) => `${ORIGIN}/w/${id}/api/auth/enter/`;

describe("workspace session", () => {
  it("redeems a pass, keeps the access token in memory and ignores a refresh in the body", async () => {
    const server = happyBackend().on("POST", `/w/${WS_A}/api/auth/enter/`, {
      body: { access: "acc", refresh: "must-not-be-kept", user },
    });
    const { client } = setup(server);
    const session = client.workspace(WS_A);
    expect(await session.redeem(enterUrl(WS_A), "pass")).toEqual({ status: "ok", user });
    expect(session.isSignedIn()).toBe(true);
    await session.me();
    expect(server.to(`/w/${WS_A}/api/auth/me/`)[0]!.headers.get("Authorization")).toBe("Bearer acc");
    expect(JSON.stringify(session)).not.toContain("acc");
    expect(localStorage.length + sessionStorage.length).toBe(0);
    expect(document.cookie).toBe("");
  });

  it("answers the second-factor challenge, then finishes with verifyMfa", async () => {
    const server = happyBackend()
      .on("POST", `/w/${WS_A}/api/auth/enter/`, { body: { mfa_required: true, mfa_method: "totp", ticket: "mt" } })
      .on("POST", `/w/${WS_A}/api/auth/login/verify/`, { body: { access: "acc", user } });
    const { client } = setup(server);
    const session = client.workspace(WS_A);
    expect(await session.redeem(enterUrl(WS_A), "pass")).toEqual({ status: "mfa_required", ticket: "mt", mfaMethod: "totp" });
    expect(session.isSignedIn()).toBe(false);
    await session.verifyMfa("mt", "123456", { trustDevice: true });
    expect(session.isSignedIn()).toBe(true);
    expect(server.to(`/w/${WS_A}/api/auth/login/verify/`)[0]!.body).toMatchObject({ ticket: "mt", trust_device: true });
  });

  it("only takes a pass to its own workspace and only sends the token there", async () => {
    const { client, server } = setup();
    const session = client.workspace(WS_A);
    await expect(session.redeem(enterUrl(WS_B), "pass")).rejects.toMatchObject({ code: "enter_url_mismatch" });
    await session.redeem(enterUrl(WS_A), "pass");
    await expect(session.fetch("https://evil.example.net/steal")).rejects.toMatchObject({ code: "foreign_url" });
    await expect(session.fetch(`${ORIGIN}/w/${WS_B}/api/auth/me/`)).rejects.toMatchObject({ code: "foreign_url" });
    expect(server.calls.some((call) => call.url.includes("evil"))).toBe(false);
  });

  it("refreshes once for every request that failed together", async () => {
    const server = happyBackend().on("GET", `/w/${WS_A}/api/v1/items/`, (call) =>
      call.headers.get("Authorization") === `Bearer access-${WS_A}-2` ? { body: [] } : { status: 401, body: { detail: "expired" } },
    );
    const { client } = setup(server);
    const session = client.workspace(WS_A);
    await session.redeem(enterUrl(WS_A), "pass");
    const answers = await Promise.all([1, 2, 3].map(() => session.fetch("/api/v1/items/")));
    expect(answers.map((response) => response.status)).toEqual([200, 200, 200]);
    expect(server.to(`/w/${WS_A}/api/auth/token/refresh/`)).toHaveLength(1);
    expect(server.to(`/w/${WS_A}/api/auth/token/refresh/`)[0]!.credentials).toBe("include");
  });

  it("signs out when the refresh is refused", async () => {
    const server = happyBackend()
      .on("POST", `/w/${WS_A}/api/auth/token/refresh/`, { status: 401, body: { detail: "x", code: "token_not_valid" } })
      .on("GET", `/w/${WS_A}/api/v1/items/`, { status: 401, body: { detail: "expired" } });
    const { client } = setup(server);
    const session = client.workspace(WS_A);
    const events: string[] = [];
    session.onChange((event) => events.push(event.type));
    await session.redeem(enterUrl(WS_A), "pass");
    const response = await session.fetch("/api/v1/items/");
    expect(response.status).toBe(401);
    expect(session.isSignedIn()).toBe(false);
    expect(session.getSnapshot()).toEqual({ status: "signed-out", user: null });
    expect(events).toEqual(["signed-in", "signed-out"]);
  });

  it("restores after a reload from the refresh cookie", async () => {
    const { client, server } = setup();
    const session = client.workspace(WS_A);
    expect(session.getSnapshot().status).toBe("checking");
    expect(await session.restore()).toBe(true);
    expect(session.getSnapshot()).toEqual({ status: "signed-in", user });
    expect(server.to(`/w/${WS_A}/api/auth/me/`)[0]!.headers.get("Authorization")).toBe(`Bearer access-${WS_A}-2`);
  });

  it("logs out on the server with the token and forgets it here", async () => {
    const { client, server } = setup();
    const session = client.workspace(WS_A);
    await session.redeem(enterUrl(WS_A), "pass");
    await session.logout();
    expect(server.to(`/w/${WS_A}/api/auth/logout/`)[0]!.headers.get("Authorization")).toBe(`Bearer access-${WS_A}`);
    expect(session.isSignedIn()).toBe(false);
    expect(client.active()).toBeNull();
  });

  it("holds one workspace token at a time: switching logs the previous one out", async () => {
    const { client, server } = setup();
    const first = client.workspace(WS_A);
    await first.redeem(enterUrl(WS_A), "pass");
    expect(client.active()).toBe(first);
    const second = client.workspace(WS_B);
    await second.redeem(enterUrl(WS_B), "pass");
    expect(first.isSignedIn()).toBe(false);
    expect(client.active()).toBe(second);
    await Promise.resolve();
    expect(server.to(`/w/${WS_A}/api/auth/logout/`)[0]!.headers.get("Authorization")).toBe(`Bearer access-${WS_A}`);
  });

  it("throws away a refresh that lands after the session was dropped", async () => {
    let release: () => void = () => undefined;
    const server = happyBackend().on(
      "POST",
      `/w/${WS_A}/api/auth/token/refresh/`,
      () => new Promise((resolve) => (release = () => resolve({ body: { access: "late" } }))),
    );
    const { client } = setup(server);
    const session = client.workspace(WS_A);
    const pending = session.refresh();
    await Promise.resolve();
    session.drop();
    release();
    expect(await pending).toBe(false);
    expect(session.isSignedIn()).toBe(false);
  });

  it("uses the address from the central list outside path mode", () => {
    const { client } = setup();
    const session = client.workspace(WS_A, { url: "https://acme.example.com/" });
    expect(session.baseUrl).toBe("https://acme.example.com");
    expect(client.workspace(WS_A, { url: "https://acme.example.com" })).toBe(session);
    expect(client.workspace(WS_A)).toBe(session);
  });
});
