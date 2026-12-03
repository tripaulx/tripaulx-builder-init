import { describe, expect, it } from "vitest";

import { CENTRAL_SESSION_HEADER } from "../src/core/central";
import { createTripaulxClient } from "../src/core/client";
import { ORIGIN, WS_A, WS_B, fakeServer, happyBackend, workspace } from "./fake-server";
import { loginSetup, proven } from "./login-helpers";

const invited = workspace(WS_B, {
  role: "admin",
  invitation: { expires_at: "2030-01-08T12:00:00Z", full_name: "Bia Souza" },
});
const input = {
  fullName: "Beatriz Souza",
  password: "a-new-password-77",
  passwordConfirm: "a-new-password-77",
  fields: { tax_id: "52998224725", workspace: "forged", password: "forged" },
};

/** A backend that lists one workspace and one invitation, then accepts it. */
function invitationBackend() {
  return happyBackend()
    .on("POST", "/api/central/code/", {
      body: { session: "central-1", expires_in: 43200, workspaces: [workspace(WS_A), invited] },
    })
    .on("POST", "/api/central/invitations/accept/", {
      body: { workspaces: [workspace(WS_A), workspace(WS_B, { role: "admin", unlocked: true })] },
    });
}

describe("informative invitations", () => {
  it("maps the invitation entry of the list", async () => {
    const server = invitationBackend();
    const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
    const { workspaces } = await client.central.code("t1", "123456");
    expect(workspaces[0]!.invitation).toBeUndefined();
    expect(workspaces[1]).toMatchObject({
      id: WS_B,
      role: "admin",
      invitation: { expiresAt: "2030-01-08T12:00:00Z", fullName: "Bia Souza" },
    });
  });

  it("sends the session, the name, the password and the fields; fields never override", async () => {
    const server = invitationBackend();
    const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
    await client.central.code("t1", "123456");
    const listed = await client.central.acceptInvitation(WS_B, input);
    expect(listed[1]).toMatchObject({ id: WS_B, unlocked: true });
    const call = server.to("/api/central/invitations/accept/")[0]!;
    expect(call.headers.get(CENTRAL_SESSION_HEADER)).toBe("central-1");
    expect(call.body).toEqual({
      workspace: WS_B,
      full_name: "Beatriz Souza",
      password: "a-new-password-77",
      password_confirm: "a-new-password-77",
      tax_id: "52998224725",
    });
  });

  it("goes workspaces -> invitation -> entering -> done", async () => {
    const setup = loginSetup(invitationBackend());
    await proven(setup);
    await setup.login.chooseWorkspace(WS_B);
    expect(setup.state()).toMatchObject({ step: "invitation", selected: { id: WS_B } });
    expect(setup.server.to("/api/central/enter/")).toHaveLength(0);
    await setup.login.acceptInvitation(input);
    expect(setup.state().step).toBe("done");
    expect(setup.server.to("/api/central/enter/")[0]!.body).toEqual({ workspace: WS_B });
    expect(setup.state().session).not.toBeNull();
  });

  it("keeps the step with the error when the server refuses", async () => {
    const refused = { status: 400, body: { detail: "Fix it.", code: "invalid", field: "tax_id" } };
    const setup = loginSetup(invitationBackend().on("POST", "/api/central/invitations/accept/", refused));
    await proven(setup);
    await setup.login.chooseWorkspace(WS_B);
    await setup.login.acceptInvitation(input);
    expect(setup.state().step).toBe("invitation");
    expect(setup.state().error?.code).toBe("invalid");
    setup.login.back();
    expect(setup.state()).toMatchObject({ step: "workspaces", selected: null });
  });

  it("goes back to a fresh code when a trusted device opened the session", async () => {
    const required = { status: 403, body: { detail: "Confirm.", code: "code_required" } };
    const accepted = { body: { workspaces: [workspace(WS_B, { unlocked: true })] } };
    const server = invitationBackend().on("POST", "/api/central/invitations/accept/", required, accepted);
    const setup = loginSetup(server);
    setup.client.deviceTokens.set("dev-1");
    await proven(setup);
    await setup.login.chooseWorkspace(WS_B);
    await setup.login.acceptInvitation(input);
    expect(setup.state()).toMatchObject({ step: "code", error: null });
    const restarted = server.to("/api/central/start/").at(-1)!;
    expect(restarted.body).toEqual({ email: "jane@example.com", require_code: true });
    setup.clock.now += 60_000;
    await setup.login.resendCode();
    expect(server.to("/api/central/start/").at(-1)!.body).toMatchObject({ require_code: true });
    await setup.login.submitCode("123456");
    // The code is in: the same input goes again, no second click, no empty form.
    expect(setup.state().step).toBe("done");
    const calls = server.to("/api/central/invitations/accept/");
    expect(calls).toHaveLength(2);
    expect(calls[1]!.body).toEqual(calls[0]!.body);
    await setup.login.signOut();
    await setup.login.submitEmail("jane@example.com");
    expect(server.to("/api/central/start/").at(-1)!.body).toEqual({ email: "jane@example.com", device_token: "dev-1" });
  });

  it("forgets the typed input when the person leaves the code step", async () => {
    const required = { status: 403, body: { detail: "Confirm.", code: "code_required" } };
    const server = invitationBackend().on("POST", "/api/central/invitations/accept/", required, {
      body: { workspaces: [workspace(WS_B, { unlocked: true })] },
    });
    const setup = loginSetup(server);
    setup.client.deviceTokens.set("dev-1");
    await proven(setup);
    await setup.login.chooseWorkspace(WS_B);
    await setup.login.acceptInvitation(input);
    setup.login.back();
    await setup.login.submitEmail("jane@example.com");
    await setup.login.submitCode("123456");
    expect(setup.state().step).toBe("workspaces");
    expect(server.to("/api/central/invitations/accept/")).toHaveLength(1);
  });

  it("opens the invitation step at once for a single invitation", async () => {
    const server = invitationBackend().on("POST", "/api/central/code/", {
      body: { session: "s", expires_in: 1, workspaces: [invited] },
    });
    const setup = loginSetup(server, { autoChooseSingle: true });
    await proven(setup);
    expect(setup.state()).toMatchObject({ step: "invitation", selected: { id: WS_B } });
  });

  it("reads the invitation mode and fields of the auth config", async () => {
    const server = fakeServer().on("GET", "/api/auth/config/", {
      body: { invitation_mode: "informative", invitation_fields: { required: ["tax_id"], optional: [] } },
    });
    const config = await createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch }).config();
    expect(config.invitationMode).toBe("informative");
    expect(config.invitationFields).toEqual({ required: ["tax_id"], optional: [] });
    const old = await createTripaulxClient({ baseUrl: ORIGIN, fetch: fakeServer().on("GET", "/api/auth/config/", { body: {} }).fetch }).config();
    expect(old.invitationMode).toBeUndefined();
  });
});
