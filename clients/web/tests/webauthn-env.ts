/** A fake WebAuthn browser for jsdom. */

import { vi } from "vitest";

const bytes = (...values: number[]) => new Uint8Array(values).buffer;

export function fakeAssertion(overrides: Record<string, unknown> = {}): PublicKeyCredential {
  const response = {
    clientDataJSON: bytes(1),
    authenticatorData: bytes(2),
    signature: bytes(3),
    userHandle: bytes(4),
    ...overrides,
  };
  return {
    id: "cred-1",
    rawId: bytes(1, 2),
    type: "public-key",
    authenticatorAttachment: "platform",
    response,
    getClientExtensionResults: () => ({}),
  } as unknown as PublicKeyCredential;
}

/** Make the page a secure context with a WebAuthn API; return `credentials.get`. */
export function installWebAuthn(get = vi.fn(async () => fakeAssertion())) {
  Object.defineProperty(window, "isSecureContext", { value: true, configurable: true });
  Object.defineProperty(window, "PublicKeyCredential", { value: function PublicKeyCredential() {}, configurable: true });
  Object.defineProperty(navigator, "credentials", { value: { get, create: vi.fn() }, configurable: true });
  return get;
}

export function uninstallWebAuthn(): void {
  Object.defineProperty(window, "isSecureContext", { value: false, configurable: true });
  Reflect.deleteProperty(window, "PublicKeyCredential");
  Reflect.deleteProperty(navigator, "credentials");
}
