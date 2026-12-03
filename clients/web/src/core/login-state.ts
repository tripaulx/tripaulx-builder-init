/** State of the central login, as the screens read it. */

import { TripaulxApiError } from "./errors";
import type { CentralWorkspace, MfaChallenge } from "./types";
import type { WebAuthnErrorKind } from "./webauthn";
import type { WorkspaceSession } from "./workspace";

/**
 * - `email`: ask for the address.
 * - `code`: ask for the code that was e-mailed.
 * - `workspaces`: pick a workspace.
 * - `unlock`: type the password of the selected workspace (or use a passkey).
 * - `invitation`: the selected entry is an invitation: full name, a new
 *   password (twice) and the configured fields, then `acceptInvitation`.
 * - `entering`: trading the entry pass for the workspace's tokens.
 * - `mfa`: the workspace still asks for its authenticator code.
 * - `done`: signed in; `session` holds the workspace session.
 */
export type LoginStep = "email" | "code" | "workspaces" | "unlock" | "invitation" | "entering" | "mfa" | "done";

export interface LoginState {
  step: LoginStep;
  email: string;
  /** The address with most of the name hidden (`j***@example.com`). */
  maskedEmail: string;
  workspaces: CentralWorkspace[];
  selected: CentralWorkspace | null;
  /** The last refusal of the server, cleared by the next action. */
  error: TripaulxApiError | null;
  /** The last passkey ceremony failure (a kind, not a text). */
  passkeyError: WebAuthnErrorKind | null;
  /** Until when the server refuses this step (lockouts, throttles). */
  lockedUntil?: Date;
  /** When another code may be asked (epoch ms), or null. */
  resendAt: number | null;
  /** The second factor the workspace asks for, at the `mfa` step. */
  mfa: MfaChallenge | null;
  /** The signed-in workspace session, at the `done` step. */
  session: WorkspaceSession | null;
  busy: boolean;
}

export const INITIAL_STATE: LoginState = {
  step: "email",
  email: "",
  maskedEmail: "",
  workspaces: [],
  selected: null,
  error: null,
  passkeyError: null,
  resendAt: null,
  mfa: null,
  session: null,
  busy: false,
};

/** Hide most of the local part of an address: `jane@example.com` -> `j***@example.com`. */
export function maskEmail(email: string): string {
  const at = email.lastIndexOf("@");
  if (at < 1) return email ? `${email[0]}***` : "";
  return `${email[0]}***${email.slice(at)}`;
}

/** State patch of a failed action: the error, a lockout deadline, an expired central session. */
export function failurePatch(error: unknown, now: number, defaultLockSeconds = 60): Partial<LoginState> {
  const failure =
    error instanceof TripaulxApiError ? error : new TripaulxApiError({ status: 0, code: "unexpected", body: error });
  const patch: Partial<LoginState> = { error: failure };
  if (failure.isLockout) patch.lockedUntil = new Date(now + (failure.retryAfter ?? defaultLockSeconds) * 1000);
  if (failure.code === "session_expired") {
    Object.assign(patch, { step: "email", workspaces: [], selected: null, mfa: null, session: null });
  }
  return patch;
}

/** The state one step back from `step`, or `null` when there is no step back. */
export function backPatch(step: LoginStep): Partial<LoginState> | null {
  const base = { error: null, passkeyError: null, lockedUntil: undefined };
  if (step === "code") return { ...base, step: "email", resendAt: null };
  if (step === "unlock" || step === "invitation" || step === "mfa") {
    return { ...base, step: "workspaces", selected: null, mfa: null, session: null };
  }
  if (step === "workspaces") return { ...base, step: "email" };
  return null;
}
