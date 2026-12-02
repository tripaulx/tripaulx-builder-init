import { afterEach, describe, expect, it, vi } from "vitest";

import {
  PasskeyError,
  base64UrlToBytes,
  bytesToBase64Url,
  createPasskeyPrefetch,
  credentialToJSON,
  getAssertion,
  toRequestOptions,
  webauthnErrorKind,
} from "../src/core/webauthn";
import { installWebAuthn, uninstallWebAuthn, fakeAssertion } from "./webauthn-env";

afterEach(() => uninstallWebAuthn());

describe("base64url", () => {
  it("round-trips bytes without padding, also for large buffers", () => {
    const bytes = new Uint8Array(70_000).map((_, i) => i % 256);
    const encoded = bytesToBase64Url(bytes);
    expect(encoded).not.toMatch(/[+/=]/);
    expect(Array.from(base64UrlToBytes(encoded))).toEqual(Array.from(bytes));
    expect(bytesToBase64Url(new Uint8Array([251, 255]))).toBe("-_8");
    expect(Array.from(base64UrlToBytes("-_8="))).toEqual([251, 255]);
  });

  it("reports undecodable payloads as a PasskeyError", () => {
    expect(() => base64UrlToBytes("***")).toThrow(PasskeyError);
  });
});

describe("toRequestOptions", () => {
  it("decodes the challenge and the allowed credential ids", () => {
    const options = toRequestOptions({
      challenge: "AQID",
      rpId: "example.com",
      allowCredentials: [{ id: "BAUG", type: "public-key", transports: ["internal"] }],
      userVerification: "preferred",
    });
    expect(Array.from(new Uint8Array(options.challenge as ArrayBuffer))).toEqual([1, 2, 3]);
    const allowed = options.allowCredentials?.[0];
    expect(Array.from(new Uint8Array(allowed?.id as ArrayBuffer))).toEqual([4, 5, 6]);
    expect(allowed?.transports).toEqual(["internal"]);
    expect(options.rpId).toBe("example.com");
  });

  it("accepts the {publicKey} wrapper and refuses options without a challenge", () => {
    const options = toRequestOptions({ publicKey: { challenge: "AQID" } });
    expect(options.challenge).toBeInstanceOf(Uint8Array);
    expect(() => toRequestOptions({})).toThrow(PasskeyError);
  });
});

describe("credentialToJSON", () => {
  it("serializes an assertion the way the server parses it", () => {
    const json = credentialToJSON(fakeAssertion());
    expect(json).toMatchObject({
      id: "cred-1",
      rawId: "AQI",
      type: "public-key",
      authenticatorAttachment: "platform",
      clientExtensionResults: {},
      response: { clientDataJSON: "AQ", authenticatorData: "Ag", signature: "Aw", userHandle: "BA" },
    });
  });

  it("serializes an attestation and refuses an incomplete answer", () => {
    const attestation = fakeAssertion({ attestationObject: new Uint8Array([9]).buffer });
    expect(credentialToJSON(attestation).response).toMatchObject({ attestationObject: "CQ" });
    const broken = fakeAssertion({ signature: undefined, authenticatorData: undefined });
    expect(() => credentialToJSON(broken)).toThrow(PasskeyError);
  });
});

describe("webauthnErrorKind", () => {
  it.each([
    ["AbortError", "cancelled"],
    ["NotAllowedError", "not_allowed"],
    ["NotSupportedError", "unsupported"],
    ["SecurityError", "security"],
    ["TimeoutError", "timeout"],
    ["InvalidStateError", "unknown"],
  ])("maps %s to %s", (name, kind) => {
    expect(webauthnErrorKind(new DOMException("x", name))).toBe(kind);
    expect(webauthnErrorKind({ name })).toBe(kind);
  });

  it("maps the kit's own errors", () => {
    expect(webauthnErrorKind(new PasskeyError("unsupported", "x"))).toBe("unsupported");
    expect(webauthnErrorKind(new PasskeyError("decode", "x"))).toBe("unknown");
    expect(webauthnErrorKind("weird")).toBe("unknown");
  });
});

describe("getAssertion", () => {
  it("calls credentials.get before returning (inside the click)", async () => {
    const get = installWebAuthn();
    const pending = getAssertion({ challenge: "AQID" });
    expect(get).toHaveBeenCalledTimes(1);
    await expect(pending).resolves.toMatchObject({ id: "cred-1" });
  });

  it("rejects without support, without throwing synchronously", async () => {
    await expect(getAssertion({ challenge: "AQID" })).rejects.toMatchObject({ kind: "unsupported" });
  });
});

describe("createPasskeyPrefetch", () => {
  it("hands fresh options out once and expires them", async () => {
    let now = 0;
    const load = vi.fn(async () => ({ options: { challenge: "AQID" }, expiresIn: 300 }));
    const prefetch = createPasskeyPrefetch(load, { now: () => now });
    await prefetch.prefetch();
    expect(prefetch.take()).toEqual({ challenge: "AQID" });
    expect(prefetch.take()).toBeNull();
    await prefetch.prefetch();
    now = 90_001;
    expect(prefetch.take()).toBeNull();
  });

  it("keeps a third of a short server window and drops cleared fetches", async () => {
    let now = 0;
    let release: () => void = () => undefined;
    const load = vi.fn(
      () => new Promise<{ options: Record<string, unknown>; expiresIn: number }>((resolve) => {
        release = () => resolve({ options: { challenge: "AQID" }, expiresIn: 60 });
      }),
    );
    const prefetch = createPasskeyPrefetch(load, { now: () => now });
    const first = prefetch.prefetch();
    prefetch.clear();
    release();
    await first;
    expect(prefetch.take()).toBeNull();
    const second = prefetch.prefetch();
    release();
    await second;
    now = 20_001;
    expect(prefetch.take()).toBeNull();
  });
});
