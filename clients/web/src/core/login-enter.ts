/**
 * Entering a workspace from the central login, kept apart from the login
 * controller: ask the central side for the pass, then hand it to the
 * workspace. The controller turns the outcome into its next step.
 */
import type { TripaulxClient } from "./client";
import { TripaulxApiError } from "./errors";
import type { CentralWorkspace, MfaChallenge } from "./types";
import type { WorkspaceSession } from "./workspace";

export type EnterOutcome =
  | { kind: "locked" }
  | { kind: "mfa"; mfa: MfaChallenge; session: WorkspaceSession }
  | { kind: "done"; session: WorkspaceSession };

/**
 * Mint the pass of `selected` and redeem it. `locked` means the workspace is
 * no longer unlocked on the server (expected: ask again, no error); any other
 * refusal is thrown.
 */
export async function enterWorkspace(client: TripaulxClient, selected: CentralWorkspace): Promise<EnterOutcome> {
  let pass;
  try {
    pass = await client.central.enter(selected.id);
  } catch (error) {
    if (error instanceof TripaulxApiError && error.code === "password_required") return { kind: "locked" };
    throw error;
  }
  const session = client.workspace(selected.id, { url: selected.url });
  const result = await session.redeem(pass.enterUrl, pass.entryPass);
  if (result.status === "mfa_required") {
    const { status: _status, ...mfa } = result;
    return { kind: "mfa", mfa, session };
  }
  return { kind: "done", session };
}
