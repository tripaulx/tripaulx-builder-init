/**
 * The browser half of unlocking with a passkey, kept apart from the login
 * controller: get an assertion from a ceremony already started inside the
 * click (Safari's user-gesture rule), or start one with fresh options.
 *
 * API errors are rethrown for the controller to report; WebAuthn failures
 * (cancelled, unsupported, ...) come back as a kind, never as a message.
 */
import type { CentralApi } from "./central";
import { TripaulxApiError } from "./errors";
import { type WebAuthnErrorKind, getAssertion, webauthnErrorKind } from "./webauthn";

export type AssertionOutcome = { assertion: Record<string, unknown> } | { failed: WebAuthnErrorKind };

export async function obtainAssertion(
  central: CentralApi,
  workspaceId: string,
  ceremony: Promise<Record<string, unknown>> | null,
  signal?: AbortSignal,
): Promise<AssertionOutcome> {
  try {
    const fresh = ceremony ?? getAssertion((await central.passkeyOptions(workspaceId)).options, signal);
    return { assertion: await fresh };
  } catch (error) {
    if (error instanceof TripaulxApiError) throw error;
    return { failed: webauthnErrorKind(error) };
  }
}
