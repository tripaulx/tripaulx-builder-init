/**
 * Sign-out of the central login: every workspace first, then the central side.
 *
 * After a reload the client holds no session object, yet the refresh cookies
 * of the workspaces entered in this central session are still there (HttpOnly,
 * path `/w/<id>/`). The central `forget` never touches workspace tokens, so
 * each workspace unlocked in the central list is logged out too (its refresh
 * token revoked): nobody walks back in on this browser after "sign out".
 */

import type { TripaulxClient } from "./client";
import type { LoginState } from "./login-state";
import type { CentralWorkspace } from "./types";
import type { WorkspaceSession } from "./workspace";

/** Workspaces that may hold a refresh cookie: unlocked in the central session. */
async function entered(client: TripaulxClient, state: LoginState): Promise<CentralWorkspace[]> {
  let listed = state.workspaces;
  if (listed.length === 0) {
    try {
      listed = await client.central.workspaces();
    } catch {
      return [];
    }
  }
  return listed.filter((item) => item.unlocked);
}

/** Log out the workspaces this browser may hold, then end the central session. */
export async function signOutEverywhere(client: TripaulxClient, state: LoginState): Promise<void> {
  const sessions = new Set<WorkspaceSession>();
  const active = client.active() ?? state.session;
  if (active) sessions.add(active);
  for (const item of await entered(client, state)) sessions.add(client.workspace(item.id, { url: item.url }));
  await Promise.allSettled([...sessions].map((session) => session.logout()));
  await Promise.allSettled([client.central.forget()]);
}
