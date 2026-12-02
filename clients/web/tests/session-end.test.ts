import { describe, expect, it } from "vitest";

import { createTripaulxClient } from "../src/core/client";
import { ORIGIN, WS_A, WS_B, happyBackend, workspace } from "./fake-server";
import { loginSetup, proven } from "./login-helpers";

const enterUrl = (id: string) => `${ORIGIN}/w/${id}/api/auth/enter/`;
const listed = { body: { workspaces: [workspace(WS_A, { unlocked: true }), workspace(WS_B)] } };

describe("sign-out after a reload", () => {
  it("logs out every unlocked workspace of the central list, then the central session", async () => {
    const setup = loginSetup(happyBackend().on("GET", "/api/central/workspaces/", listed));
    await setup.login.restore();
    expect(setup.state().step).toBe("workspaces");
    expect(setup.client.active()).toBeNull();
    await setup.login.signOut();
    expect(setup.server.to(`/w/${WS_A}/api/auth/token/refresh/`)).toHaveLength(1);
    expect(setup.server.to(`/w/${WS_A}/api/auth/logout/`)[0]!.headers.get("Authorization")).toBe(`Bearer access-${WS_A}-2`);
    expect(setup.server.to(`/w/${WS_B}/api/auth/token/refresh/`)).toHaveLength(0);
    expect(setup.server.to("/api/central/forget/")).toHaveLength(1);
    expect(setup.state().step).toBe("email");
  });

  it("reads the central list when the page has none yet", async () => {
    const setup = loginSetup(happyBackend().on("GET", "/api/central/workspaces/", listed));
    await setup.login.signOut();
    expect(setup.server.to("/api/central/workspaces/")).toHaveLength(1);
    expect(setup.server.to(`/w/${WS_A}/api/auth/logout/`)).toHaveLength(1);
    expect(setup.server.to("/api/central/forget/")).toHaveLength(1);
  });
});

describe("the end of the session reached at done", () => {
  const unlocked = () =>
    happyBackend().on("POST", "/api/central/code/", {
      body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A, { unlocked: true }), workspace(WS_B, { unlocked: true })] },
    });

  it("goes back to the workspaces when the session signs out", async () => {
    const setup = loginSetup(unlocked());
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    expect(setup.state().step).toBe("done");
    setup.state().session!.drop();
    expect(setup.state()).toMatchObject({ step: "workspaces", session: null, selected: null });
    await setup.login.chooseWorkspace(WS_A);
    expect(setup.state().step).toBe("done");
  });

  it("stays on the new workspace when a switch logs the previous one out", async () => {
    const setup = loginSetup(unlocked());
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    await setup.login.chooseWorkspace(WS_B);
    expect(setup.state().step).toBe("done");
    expect(setup.state().session!.id).toBe(WS_B);
    expect(setup.client.active()!.id).toBe(WS_B);
  });
});

describe("a session that was logged out", () => {
  it("is not brought back by a late 401 of a request sent before", async () => {
    let answer: (reply: { status: number; body: unknown }) => void = () => undefined;
    const server = happyBackend().on("GET", `/w/${WS_A}/api/v1/items/`, () => new Promise((resolve) => (answer = resolve)));
    const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
    const session = client.workspace(WS_A);
    await session.redeem(enterUrl(WS_A), "pass");
    const pending = session.fetch("/api/v1/items/");
    await Promise.resolve();
    await session.logout();
    answer({ status: 401, body: { detail: "expired" } });
    expect((await pending).status).toBe(401);
    expect(server.to(`/w/${WS_A}/api/auth/token/refresh/`)).toHaveLength(0);
    expect(session.isSignedIn()).toBe(false);
    expect(client.active()).toBeNull();
  });
});

describe("the token stays inside the workspace address", () => {
  it("refuses paths that climb out of it, encoded or not", async () => {
    const server = happyBackend().on("GET", `/w/${WS_A}/api/v1/items/`, { body: [] });
    const session = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch }).workspace(WS_A);
    await expect(session.redeem(`${ORIGIN}/w/${WS_A}/../${WS_B}/api/auth/enter/`, "pass")).rejects.toMatchObject({
      code: "enter_url_mismatch",
    });
    await session.redeem(enterUrl(WS_A), "pass");
    for (const path of [`../${WS_B}/api/auth/me/`, `/api/../../${WS_B}/api/x`, `%2e%2e/${WS_B}/api/x`, `${ORIGIN}/w/${WS_A}/../${WS_B}/x`, `..%2F${WS_B}/api/x`]) {
      await expect(session.fetch(path)).rejects.toMatchObject({ code: "foreign_url" });
    }
    expect(server.calls.some((call) => call.path.includes(WS_B))).toBe(false);
    expect((await session.fetch("/api/v1/items/")).status).toBe(200);
  });
});
