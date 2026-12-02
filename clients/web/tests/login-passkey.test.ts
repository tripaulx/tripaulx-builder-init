import { afterEach, describe, expect, it, vi } from "vitest";

import { WS_A, happyBackend, workspace } from "./fake-server";
import { loginSetup, proven } from "./login-helpers";
import { fakeAssertion, installWebAuthn, uninstallWebAuthn } from "./webauthn-env";

afterEach(() => uninstallWebAuthn());

function passkeyBackend() {
  return happyBackend()
    .on("POST", "/api/central/code/", {
      body: { session: "s", expires_in: 1, workspaces: [workspace(WS_A, { passkey: true })] },
    })
    .on("POST", "/api/central/passkey/options/", { body: { options: { challenge: "AQID" }, expires_in: 300 } })
    .on("POST", "/api/central/passkey/verify/", { body: { workspaces: [workspace(WS_A, { passkey: true, unlocked: true })] } });
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("unlock with a passkey", () => {
  it("prefetches the options and starts the ceremony inside the click", async () => {
    const get = installWebAuthn();
    const setup = loginSetup(passkeyBackend());
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    await flush();
    expect(setup.server.to("/api/central/passkey/options/")).toHaveLength(1);
    const done = setup.login.unlockWithPasskey();
    expect(get).toHaveBeenCalledTimes(1);
    await done;
    expect(setup.server.to("/api/central/passkey/verify/")[0]!.body).toMatchObject({
      workspace: WS_A,
      credential: { id: "cred-1", type: "public-key" },
    });
    expect(setup.state().step).toBe("done");
  });

  it("reports the ceremony failure as a kind and prefetches again", async () => {
    installWebAuthn(vi.fn(async () => Promise.reject(new DOMException("no", "NotAllowedError"))));
    const setup = loginSetup(passkeyBackend());
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    await flush();
    await setup.login.unlockWithPasskey();
    expect(setup.state()).toMatchObject({ step: "unlock", passkeyError: "not_allowed", error: null });
    await flush();
    expect(setup.server.to("/api/central/passkey/options/")).toHaveLength(2);
    expect(setup.server.to("/api/central/passkey/verify/")).toHaveLength(0);
  });

  it("shows the server refusal of the assertion as an error", async () => {
    installWebAuthn(vi.fn(async () => fakeAssertion()));
    const server = passkeyBackend().on("POST", "/api/central/passkey/verify/", {
      status: 401,
      body: { detail: "The passkey could not be verified.", code: "passkey_failed" },
    });
    const setup = loginSetup(server);
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    await flush();
    await setup.login.unlockWithPasskey();
    expect(setup.state().step).toBe("unlock");
    expect(setup.state().error?.code).toBe("passkey_failed");
  });

  it("does not prefetch where passkeys cannot work", async () => {
    const setup = loginSetup(passkeyBackend());
    await proven(setup);
    await setup.login.chooseWorkspace(WS_A);
    await flush();
    expect(setup.server.to("/api/central/passkey/options/")).toHaveLength(0);
    await setup.login.unlockWithPasskey();
    expect(setup.state().passkeyError).toBe("unsupported");
    expect(setup.server.to("/api/central/passkey/options/")).toHaveLength(0);
  });
});
