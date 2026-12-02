/**
 * WebAuthn in the browser: support checks, JSON <-> binary, error kinds.
 *
 * The server speaks the JSON form of WebAuthn (base64url strings); the
 * browser API wants ArrayBuffers. These helpers convert both ways and turn
 * browser exceptions into a few stable kinds. Kinds are not texts: the app
 * picks the words in its own language.
 */

import { PasskeyError, base64UrlToBytes, bytesToBase64Url } from "./base64url";
import type { RequestOptionsJSON } from "./types";

export { PasskeyError, base64UrlToBytes, bytesToBase64Url } from "./base64url";

export type WebAuthnErrorKind = "cancelled" | "not_allowed" | "unsupported" | "security" | "timeout" | "unknown";

/**
 * Synchronous, side-effect free gate: use it to show or enable the button.
 *
 * Requires a secure context (https or localhost): elsewhere the ceremony
 * would fail with a SecurityError after the person already clicked.
 */
export function passkeySupported(): boolean {
  return (
    typeof window !== "undefined" &&
    window.isSecureContext === true &&
    typeof window.PublicKeyCredential !== "undefined" &&
    typeof navigator !== "undefined" &&
    typeof navigator.credentials?.get === "function"
  );
}

/**
 * Whether a built-in authenticator with user verification exists (Touch ID,
 * Face ID, Windows Hello, screen lock). Informational only: never hide the
 * passkey button because of it, since security keys and phones (QR code)
 * still work. Resolves `false` after 1.5 s, as the probe hangs on some setups.
 */
export async function platformPasskeyAvailable(timeoutMs = 1500): Promise<boolean> {
  if (!passkeySupported()) return false;
  try {
    const probe = window.PublicKeyCredential?.isUserVerifyingPlatformAuthenticatorAvailable?.();
    if (!probe) return false;
    const timeout = new Promise<boolean>((resolve) => setTimeout(() => resolve(false), timeoutMs));
    return (await Promise.race([probe, timeout])) === true;
  } catch {
    return false;
  }
}

function decodeDescriptors(items: unknown): PublicKeyCredentialDescriptor[] | undefined {
  if (!Array.isArray(items)) return undefined;
  return items.map((item: Record<string, unknown>) => ({
    ...item,
    type: "public-key",
    id: typeof item.id === "string" ? base64UrlToBytes(item.id) : (item.id as BufferSource),
  })) as PublicKeyCredentialDescriptor[];
}

/** Turn the server's request options (JSON) into what `credentials.get` takes. */
export function toRequestOptions(json: RequestOptionsJSON): PublicKeyCredentialRequestOptions {
  const source = (
    typeof json.publicKey === "object" && json.publicKey !== null ? json.publicKey : json
  ) as Record<string, unknown>;
  if (typeof source.challenge !== "string") {
    throw new PasskeyError("decode", "The passkey options have no challenge.");
  }
  const options = { ...source, challenge: base64UrlToBytes(source.challenge) } as Record<string, unknown>;
  const allow = decodeDescriptors(source.allowCredentials);
  if (allow) options.allowCredentials = allow;
  return options as unknown as PublicKeyCredentialRequestOptions;
}

type AnyResponse = AuthenticatorResponse &
  Partial<AuthenticatorAttestationResponse> &
  Partial<AuthenticatorAssertionResponse>;

/**
 * The JSON the server parses (py_webauthn): `{id, rawId, type, response, ...}`.
 *
 * The branch is picked by duck typing, not `instanceof`: across realms
 * (iframes), with polyfills or with the global missing, `instanceof` fails
 * silently and the request leaves without its signature.
 */
export function credentialToJSON(credential: PublicKeyCredential): Record<string, unknown> {
  const response = credential.response as AnyResponse;
  const inner: Record<string, unknown> = { clientDataJSON: bytesToBase64Url(response.clientDataJSON) };
  if (response.attestationObject) {
    inner.attestationObject = bytesToBase64Url(response.attestationObject);
    const transports = response.getTransports?.();
    if (transports) inner.transports = transports;
  } else if (response.authenticatorData && response.signature) {
    inner.authenticatorData = bytesToBase64Url(response.authenticatorData);
    inner.signature = bytesToBase64Url(response.signature);
    inner.userHandle = response.userHandle ? bytesToBase64Url(response.userHandle) : null;
  } else {
    throw new PasskeyError("no_credential", "The authenticator returned an incomplete answer.");
  }
  const json: Record<string, unknown> = {
    id: credential.id,
    rawId: bytesToBase64Url(credential.rawId),
    type: credential.type,
    response: inner,
    clientExtensionResults: credential.getClientExtensionResults?.() ?? {},
  };
  if (typeof credential.authenticatorAttachment === "string") {
    json.authenticatorAttachment = credential.authenticatorAttachment;
  }
  return json;
}

/**
 * Run the sign-in ceremony and return the assertion as JSON.
 *
 * NOT async on purpose: `navigator.credentials.get` is called before this
 * function returns, inside the click that called it. Safari only allows the
 * ceremony during that "user gesture"; an `await` (a network round trip)
 * before the call would spend it. Fetch the options BEFORE the click (see
 * `createPasskeyPrefetch`).
 */
export function getAssertion(optionsJSON: RequestOptionsJSON, signal?: AbortSignal): Promise<Record<string, unknown>> {
  if (!passkeySupported()) {
    return Promise.reject(new PasskeyError("unsupported", "This browser cannot use passkeys here."));
  }
  let publicKey: PublicKeyCredentialRequestOptions;
  try {
    publicKey = toRequestOptions(optionsJSON);
  } catch (error) {
    return Promise.reject(error);
  }
  return navigator.credentials.get({ publicKey, signal }).then((credential) => {
    if (!credential) throw new PasskeyError("no_credential", "No passkey was returned.");
    return credentialToJSON(credential as PublicKeyCredential);
  });
}

const KINDS: Record<string, WebAuthnErrorKind> = {
  AbortError: "cancelled",
  NotAllowedError: "not_allowed",
  NotSupportedError: "unsupported",
  ConstraintError: "unsupported",
  SecurityError: "security",
  TimeoutError: "timeout",
};

/**
 * The kind of a ceremony failure, for the app to word.
 *
 * `not_allowed` is what browsers answer for "cancelled", "timed out" and "no
 * passkey of this account here" alike: they do not tell them apart on purpose.
 */
export function webauthnErrorKind(error: unknown): WebAuthnErrorKind {
  if (error instanceof PasskeyError) return error.kind === "unsupported" ? "unsupported" : "unknown";
  const name = typeof error === "object" && error !== null ? (error as { name?: unknown }).name : undefined;
  return (typeof name === "string" && KINDS[name]) || "unknown";
}

export { createPasskeyPrefetch, PASSKEY_OPTIONS_MAX_AGE_MS } from "./prefetch";
export type { PasskeyPrefetch } from "./prefetch";
