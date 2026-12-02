/** base64url without padding, the encoding of every WebAuthn binary field. */

/** A payload the browser cannot decode (bad base64url from the server). */
export class PasskeyError extends Error {
  readonly kind: "unsupported" | "decode" | "no_credential";

  constructor(kind: PasskeyError["kind"], message: string) {
    super(message);
    this.name = "PasskeyError";
    this.kind = kind;
  }
}

/**
 * Encode bytes as base64url without padding.
 *
 * Works in chunks: `String.fromCharCode(...bytes)` with a spread overflows the
 * call stack on large buffers, and the limit of JavaScriptCore (Safari) is far
 * lower than V8's.
 */
export function bytesToBase64Url(bytes: ArrayBuffer | ArrayBufferView): string {
  const view =
    bytes instanceof Uint8Array
      ? bytes
      : ArrayBuffer.isView(bytes)
        ? new Uint8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength)
        : new Uint8Array(bytes);
  const CHUNK = 8192;
  let binary = "";
  for (let i = 0; i < view.length; i += CHUNK) {
    binary += String.fromCharCode.apply(null, Array.from(view.subarray(i, i + CHUNK)));
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

/** Decode base64url (with or without padding) into bytes. */
export function base64UrlToBytes(value: string): Uint8Array<ArrayBuffer> {
  const b64 = value.replace(/-/g, "+").replace(/_/g, "/");
  const remainder = b64.length % 4;
  const padded = remainder === 0 ? b64 : b64 + "=".repeat(4 - remainder);
  let binary: string;
  try {
    binary = atob(padded);
  } catch {
    // atob throws InvalidCharacterError, a name outside the WebAuthn
    // vocabulary: report it as a payload problem, not a ceremony error.
    throw new PasskeyError("decode", "The server sent passkey data that cannot be decoded.");
  }
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}
