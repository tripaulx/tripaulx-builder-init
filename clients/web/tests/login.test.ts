import { describe, expect, it } from "vitest";

import { WS_A, WS_B, happyBackend, workspace } from "./fake-server";
import { loginSetup, proven } from "./login-helpers";

const locked = { status: 429, body: { detail: "Too many attempts.", code: "locked", retry_after: 120 } };

describe("central login state machine", () => {
  it("goes e-mail -> code -> workspaces", async () => {
    const setup = loginSetup();
    expect(setup.state().step).toBe("email");
    await setup.login.submitEmail("  jane@example.com ");
    expect(setup.state()).toMatchObject({ step: "code", email: "jane@example.com", maskedEmail: "j***@example.com" });
    expect(setup.state().resendAt).toBe(setup.clock.now + 60_000);
    await setup.login.submitCode("123456");
    expect(setup.state().step).toBe("workspaces");
    expect(setup.state().workspaces.map((item) => item.id)).toEqual([WS_A, WS_B]);
  });

  it("resends the code only after the countdown", async () => {
    const setup = loginSetup();
    await setup.login.submitEmail("jane@example.com");
    await setup.login.resendCode();
    expect(setup.server.to("/api/central/start/")).toHaveLength(1);
    setup.clock.now += 60_000;
    await setup.login.resendCode();
    expect(setup.server.to("/api/central/start/")).toHaveLength(2);
    expect(setup.state().resendAt).toBe(setup.clock.now + 60_000);
  });

  it("keeps a wrong code on the code step with the error", async () => {
    const server = happyBackend().on("POST", "/api/central/code/", {
      status: 400,
      body: { detail: "Invalid or expired code.", code: "invalid_code" },
    });
    const setup = loginSetup(server);
    await setup.login.submitEmail("jane@example.com");
    await setup.login.submitCode("000000");
    expect(setup.state()).toMatchObject({ step: "code", busy: false });
    expect(setup.state().error?.code).toBe("invalid_code");
  });

  it("locks the step for retryAfter seconds on 429 and 423", async () => {
    for (const status of [429, 423]) {
      const server = happyBackend().on("POST", "/api/central/password/", { ...locked, status });
      const setup = loginSetup(server);
      await proven(setup);
      await setup.login.chooseWorkspace(WS_A);
      await setup.login.unlockWithPassword("secret");
      expect(setup.state().step).toBe("unlock");
      expect(setup.state().lockedUntil?.getTime()).toBe(setup.clock.now + 120_000);
      expect(setup.state().error?.isLockout).toBe(true);
    }
  });

  it("unlocks with the password, enters and ends at done", async () => {
    const server = happyBackend().on("POST", "/api/central/password/", {
      body: { workspaces: [workspace(WS_A, { unlocked: true }), workspace(WS_B)] },
    });
    const setup = loginSetup(server);
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    expect(setup.state()).toMatchObject({ step: "unlock", selected: { id: WS_A } });
    await setup.login.unlockWithPassword("secret");
    expect(setup.state().step).toBe("done");
    expect(setup.state().session?.isSignedIn()).toBe(true);
    expect(setup.client.active()?.id).toBe(WS_A);
    expect(setup.server.to("/api/central/password/")[0]!.body).toEqual({ workspace: WS_A, password: "secret" });
  });

  it("keeps a wrong password on the unlock step", async () => {
    const server = happyBackend().on("POST", "/api/central/password/", {
      status: 401,
      body: { detail: "Incorrect password.", code: "invalid_password" },
    });
    const setup = loginSetup(server);
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    await setup.login.unlockWithPassword("wrong");
    expect(setup.state()).toMatchObject({ step: "unlock", selected: { id: WS_A } });
    expect(setup.state().error?.code).toBe("invalid_password");
  });

  it("goes back to unlock when the enter step answers password_required", async () => {
    const server = happyBackend()
      .on("POST", "/api/central/code/", {
        body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A, { unlocked: true })] },
      })
      .on("POST", "/api/central/enter/", {
        status: 403,
        body: { detail: "Type the password.", code: "password_required", password_required: true },
      });
    const setup = loginSetup(server);
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    expect(setup.state()).toMatchObject({ step: "unlock", error: null, selected: { id: WS_A, unlocked: false } });
  });

  it("asks for the authenticator code after the pass, then finishes", async () => {
    const server = happyBackend()
      .on("POST", "/api/central/code/", {
        body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A, { unlocked: true })] },
      })
      .on("POST", `/w/${WS_A}/api/auth/enter/`, { body: { mfa_required: true, mfa_method: "totp", ticket: "mt" } })
      .on(
        "POST",
        `/w/${WS_A}/api/auth/login/verify/`,
        { status: 400, body: { detail: "Invalid authenticator code.", code: "totp_failed" } },
        { body: { access: "acc", user: { id: "u1", email: "jane@example.com" } } },
      );
    const setup = loginSetup(server);
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    expect(setup.state()).toMatchObject({ step: "mfa", mfa: { ticket: "mt", mfaMethod: "totp" } });
    await setup.login.submitMfa("000000");
    expect(setup.state()).toMatchObject({ step: "mfa" });
    expect(setup.state().error?.code).toBe("totp_failed");
    await setup.login.submitMfa("123456");
    expect(setup.state()).toMatchObject({ step: "done", mfa: null });
  });

  it("starts over at the e-mail when the central session expired", async () => {
    const server = happyBackend().on("POST", "/api/central/enter/", {
      status: 401,
      body: { detail: "Your session expired.", code: "session_expired" },
    });
    const setup = loginSetup(server);
    await setup.login.submitEmail("jane@example.com");
    await setup.login.submitCode("1");
    await setup.login.loadWorkspaces();
    const unlocked = setup.state().workspaces.map((item) => ({ ...item, unlocked: true }));
    server.on("GET", "/api/central/workspaces/", { body: { workspaces: unlocked } });
    await setup.login.loadWorkspaces();
    await setup.login.chooseWorkspace(WS_A);
    expect(setup.state()).toMatchObject({ step: "email", email: "jane@example.com", workspaces: [] });
    expect(setup.state().error?.code).toBe("session_expired");
  });

  it("skips the code for a trusted browser and keeps its token", async () => {
    const server = happyBackend().on(
      "POST",
      "/api/central/code/",
      { body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A)], device_token: "dev", device_token_max_age: 60 } },
    );
    const setup = loginSetup(server);
    await proven(setup, { trustDevice: true });
    expect(setup.client.deviceTokens.get()).toBe("dev");
    server.on("POST", "/api/central/start/", { body: { session: "s2", expires_in: 1, workspaces: [workspace(WS_A)] } });
    setup.login.reset();
    await setup.login.submitEmail("jane@example.com");
    expect(setup.state().step).toBe("workspaces");
    expect(setup.server.to("/api/central/start/").at(-1)!.body).toMatchObject({ device_token: "dev" });
  });

  it("enters at once with autoChooseSingle when the only workspace is unlocked", async () => {
    const server = happyBackend().on("POST", "/api/central/code/", {
      body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A, { unlocked: true })] },
    });
    const setup = loginSetup(server, { autoChooseSingle: true });
    await proven(setup);
    expect(setup.state().step).toBe("done");
  });

  it("walks back one step at a time and resets", async () => {
    const setup = loginSetup();
    await setup.login.submitEmail("jane@example.com");
    setup.login.back();
    expect(setup.state()).toMatchObject({ step: "email", resendAt: null });
    await setup.login.submitEmail("jane@example.com");
    await setup.login.submitCode("1");
    await setup.login.chooseWorkspace(WS_B);
    setup.login.back();
    expect(setup.state()).toMatchObject({ step: "workspaces", selected: null });
    setup.login.back();
    expect(setup.state().step).toBe("email");
    setup.login.reset();
    expect(setup.state()).toMatchObject({ step: "email", email: "", workspaces: [] });
  });

  it("ignores a second action while one runs", async () => {
    const setup = loginSetup();
    await Promise.all([setup.login.submitEmail("jane@example.com"), setup.login.submitEmail("jane@example.com")]);
    expect(setup.server.to("/api/central/start/")).toHaveLength(1);
  });

  it("signs out of the central login and of the workspace", async () => {
    const server = happyBackend().on("POST", "/api/central/code/", {
      body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A, { unlocked: true })] },
    });
    const setup = loginSetup(server);
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    const session = setup.state().session!;
    await setup.login.signOut();
    expect(setup.server.to("/api/central/forget/")).toHaveLength(1);
    expect(setup.server.to(`/w/${WS_A}/api/auth/logout/`)).toHaveLength(1);
    expect(session.isSignedIn()).toBe(false);
    expect(setup.state().step).toBe("email");
  });
});
