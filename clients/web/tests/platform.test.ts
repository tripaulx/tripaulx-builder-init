import { describe, expect, it } from "vitest";

import { createTripaulxClient } from "../src/core/client";
import { ORIGIN, WS_A, fakeServer, happyBackend } from "./fake-server";

const staff = { id: "s1", email: "staff@example.com", role: "member" };
const rawPartner = {
  id: "p1",
  name: "Acme Accounting",
  url: "https://acme-accounting.example.com",
  active: true,
  created_at: "2026-12-02T10:00:00Z",
  clients: 2,
  owners: [{ email: "ana@example.com", accepted: false }],
};
const partner = {
  id: "p1",
  name: "Acme Accounting",
  url: "https://acme-accounting.example.com",
  active: true,
  createdAt: "2026-12-02T10:00:00Z",
  clients: 2,
  owners: [{ email: "ana@example.com", accepted: false }],
};
const PARTNERS = "/api/platform/partners/";

function staffBackend(server = fakeServer()) {
  return server
    .on("POST", "/api/auth/login/", { body: { mfa_required: true, mfa_method: "totp", ticket: "mt" } })
    .on("POST", "/api/auth/login/verify/", { body: { access: "staff-acc", refresh: "never-kept", user: staff } })
    .on("POST", "/api/auth/token/refresh/", { body: { access: "staff-acc-2" } })
    .on("GET", PARTNERS, { body: { partners: [rawPartner] } });
}

async function signedIn(server = staffBackend()) {
  const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
  const login = await client.platform.session.login("staff@example.com", "pw");
  expect(login).toEqual({ status: "mfa_required", ticket: "mt", mfaMethod: "totp" });
  await client.platform.session.verifyMfa("mt", "123456");
  return { client, server };
}

describe("platform staff", () => {
  it("signs in on the public schema and lists the partners with its own token", async () => {
    const { client, server } = await signedIn();
    expect(server.to("/api/auth/login/")[0]!.body).toEqual({ email: "staff@example.com", password: "pw", device_token: "" });
    expect(await client.platform.partners.list()).toEqual([partner]);
    expect(server.to(PARTNERS)[0]!.headers.get("Authorization")).toBe("Bearer staff-acc");
    expect(JSON.stringify(client.platform.session)).not.toContain("staff-acc");
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it("creates a partner, switches it off and resends the invitation", async () => {
    const server = staffBackend()
      .on("POST", PARTNERS, { status: 201, body: { ...rawPartner, owner_invited: true } })
      .on("PATCH", `${PARTNERS}p1/`, { body: { ...rawPartner, active: false } })
      .on("POST", `${PARTNERS}p1/resend-invitation/`, {
        body: { email: "ana@example.com", expires_at: "2026-12-09T10:00:00Z", owner_invited: true },
      });
    const { client } = await signedIn(server);
    const partners = client.platform.partners;
    const input = { name: "Acme Accounting", ownerEmail: "ana@example.com", ownerName: "Ana Souza" };
    expect(await partners.create(input)).toEqual({ ...partner, ownerInvited: true });
    expect(server.to(PARTNERS).at(-1)!.body).toEqual({
      name: "Acme Accounting",
      slug: "",
      owner_email: "ana@example.com",
      owner_name: "Ana Souza",
    });
    expect(server.to(PARTNERS).at(-1)!.headers.get("Content-Type")).toBe("application/json");
    expect((await partners.setActive("p1", false)).active).toBe(false);
    expect(server.to(`${PARTNERS}p1/`)[0]!.body).toEqual({ active: false });
    expect(await partners.resendInvitation("p1")).toEqual({
      email: "ana@example.com",
      expiresAt: "2026-12-09T10:00:00Z",
      ownerInvited: true,
    });
  });

  it("surfaces the stable error codes", async () => {
    const server = staffBackend().on("POST", PARTNERS, {
      status: 400,
      body: { detail: "This address is already taken.", code: "slug_taken", field: "slug" },
    });
    const { client } = await signedIn(server);
    const input = { name: "Acme", ownerEmail: "a@example.com", ownerName: "Ana", slug: "acme" };
    await expect(client.platform.partners.create(input)).rejects.toMatchObject({ status: 400, code: "slug_taken" });
  });

  it("refreshes once from the cookie on a 401 and retries", async () => {
    const server = staffBackend().on("GET", PARTNERS, (call) =>
      call.headers.get("Authorization") === "Bearer staff-acc-2"
        ? { body: { partners: [] } }
        : { status: 401, body: { detail: "expired" } },
    );
    const { client } = await signedIn(server);
    expect(await client.platform.partners.list()).toEqual([]);
    expect(server.to("/api/auth/token/refresh/")).toHaveLength(1);
  });

  it("stays apart from the workspaces and never sends its token to one", async () => {
    const server = staffBackend(happyBackend());
    const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
    const workspace = client.workspace(WS_A);
    await workspace.redeem(`${ORIGIN}/w/${WS_A}/api/auth/enter/`, "pass");
    await client.platform.session.login("staff@example.com", "pw");
    await client.platform.session.verifyMfa("mt", "123456");
    expect(workspace.isSignedIn()).toBe(true);
    expect(server.to(`/w/${WS_A}/api/auth/logout/`)).toHaveLength(0);
    expect(client.active()).toBe(workspace);
    await expect(client.platform.session.fetch(`/w/${WS_A}/api/auth/me/`)).rejects.toMatchObject({
      code: "foreign_url",
    });
    await expect(client.platform.session.fetch("https://evil.example.net/")).rejects.toMatchObject({
      code: "foreign_url",
    });
    for (const path of [`/w%2F${WS_A}/api/auth/me/`, `/api/..%2fw/${WS_A}/api/x`, `/W%5C${WS_A}/x`]) {
      await expect(client.platform.session.fetch(path)).rejects.toMatchObject({ code: "foreign_url" });
    }
    expect(server.calls.some((call) => call.path.includes(WS_A) && call.headers.get("Authorization")?.includes("staff"))).toBe(false);
  });
});
