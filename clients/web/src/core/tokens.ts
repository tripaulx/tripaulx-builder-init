/** Reading the token answers of a workspace (login, pass, refresh). */

import { TripaulxApiError } from "./errors";
import type { WorkspaceUser } from "./types";

/** Body of a token answer, or of a second-factor challenge. */
export interface TokenBody {
  access?: unknown;
  refresh?: unknown;
  user?: unknown;
  staff_actor?: unknown;
  mfa_required?: unknown;
  mfa_method?: unknown;
  masked_email?: unknown;
  ticket?: unknown;
  recovery_code_used?: unknown;
  device_token?: unknown;
}

/**
 * Take the access token and the user out of a token answer.
 *
 * `refresh` is deliberately not read: a browser front end keeps it in the
 * HttpOnly cookie only (server option `REFRESH_COOKIE`). If the server still
 * sends it in the body, it is dropped and the session simply ends with its
 * access token.
 */
export function applyTokens(body: TokenBody): {
  access: string;
  user: WorkspaceUser;
  staffActor: string | null;
} {
  if (typeof body.access !== "string" || !body.access) {
    throw new TripaulxApiError({ status: 0, code: "no_token", body: undefined });
  }
  const user = (typeof body.user === "object" && body.user !== null ? body.user : {}) as WorkspaceUser;
  const staffActor = typeof body.staff_actor === "string" && body.staff_actor ? body.staff_actor : null;
  return { access: body.access, user, staffActor };
}
