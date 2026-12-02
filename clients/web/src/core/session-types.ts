/** Types of a session: its state, its events and what the client hands it. */

import type { FetchLike } from "./http";
import type { WorkspaceUser } from "./types";
import type { WorkspaceSession } from "./workspace";

export type SessionStatus = "checking" | "signed-in" | "signed-out";

export interface SessionSnapshot {
  status: SessionStatus;
  user: WorkspaceUser | null;
}

export interface SessionEvent {
  type: "signed-in" | "signed-out" | "refreshed" | "user";
  session: WorkspaceSession;
}

export type SessionListener = (event: SessionEvent) => void;

/** What the client hands each session: transport and the one-at-a-time rule. */
export interface SessionHost {
  fetch: FetchLike;
  /** Called when this session gets a token; the client drops the others. */
  activate(session: WorkspaceSession): void;
  /** Addresses inside `baseUrl` that must still never get the token. */
  refuses?(url: string): boolean;
}
