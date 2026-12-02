/** The session of the workspace the page is in. */

import { useEffect, useMemo, useSyncExternalStore } from "react";

import type { WorkspaceUser } from "../core/types";
import type { SessionStatus, WorkspaceSession } from "../core/workspace";
import { useTripaulxClient } from "./provider";

export interface WorkspaceSessionState {
  status: SessionStatus;
  me: WorkspaceUser | null;
  session: WorkspaceSession;
}

/**
 * Status, user and session of one workspace.
 *
 * On first use after a reload it refreshes from the HttpOnly cookie and loads
 * the user (`checking`), then settles on `signed-in` or `signed-out`. Pass
 * `url` (from the central list) when workspaces are not routed by path.
 */
export function useWorkspaceSession(workspaceId: string, options: { url?: string } = {}): WorkspaceSessionState {
  const client = useTripaulxClient();
  const session = useMemo(() => client.workspace(workspaceId, options), [client, workspaceId, options.url]);
  const snapshot = useSyncExternalStore(
    (notify) => session.onChange(notify),
    session.getSnapshot,
    session.getSnapshot,
  );

  useEffect(() => {
    if (snapshot.status === "checking") void session.restore().catch(() => undefined);
    else if (snapshot.status === "signed-in" && !snapshot.user) void session.me().catch(() => undefined);
  }, [session, snapshot.status, snapshot.user]);

  return { status: snapshot.status, me: snapshot.user, session };
}
