/**
 * Platform staff on the public schema (`/api/platform/`).
 *
 * Staff sign in on the public schema itself, with the regular login
 * (`/api/auth/login/` + second factor), not through the central login. The
 * session is a `WorkspaceSession` whose base is the public host, with the
 * same rules as a workspace: the access token in memory only, the refresh
 * token in its HttpOnly cookie. It is not a workspace, so signing in here does
 * not sign a workspace out; but its token never goes to a workspace address
 * (`<prefix>/<id>/...`), even on the same host.
 */

import { joinUrl } from "./http";
import type { SessionHost } from "./session-types";
import { isInside } from "./urls";
import { WorkspaceSession } from "./workspace";

/** An owner of a partner: joined (`accepted`) or still invited. */
export interface PartnerOwner {
  email: string;
  accepted: boolean;
}

/** A partner workspace as platform staff see it. */
export interface PlatformPartner {
  id: string;
  name: string;
  url: string;
  active: boolean;
  createdAt: string;
  /** How many client workspaces it operates. */
  clients: number;
  owners: PartnerOwner[];
}

export interface NewPartner {
  name: string;
  ownerEmail: string;
  ownerName: string;
  /** Default: derived from the name (`acme_accounting`, `acme_accounting_2`...). */
  slug?: string;
}

export interface ResentInvitation {
  email: string;
  expiresAt: string;
  ownerInvited: true;
}

export interface PlatformPartnersApi {
  list(): Promise<PlatformPartner[]>;
  /** Builds the schema in the request (a few seconds) and e-mails the owner. */
  create(input: NewPartner): Promise<PlatformPartner & { ownerInvited: true }>;
  /** Off hides the partner endpoints in its workspace. */
  setActive(id: string, active: boolean): Promise<PlatformPartner>;
  /** A new link for an owner who has not joined yet (`owner_joined` otherwise). */
  resendInvitation(id: string): Promise<ResentInvitation>;
}

export interface PlatformApi {
  /** The staff session of the public schema: `login`, `verifyMfa`, `restore`, `logout`. */
  readonly session: WorkspaceSession;
  readonly partners: PlatformPartnersApi;
}

interface RawPartner {
  id: string;
  name: string;
  url: string;
  active: boolean;
  created_at: string;
  clients: number;
  owners: PartnerOwner[];
}

const PARTNERS = "/api/platform/partners/";

function toPartner(raw: RawPartner): PlatformPartner {
  return {
    id: String(raw.id),
    name: String(raw.name),
    url: String(raw.url),
    active: raw.active === true,
    createdAt: String(raw.created_at),
    clients: Number(raw.clients ?? 0),
    owners: Array.isArray(raw.owners)
      ? raw.owners.map((owner) => ({ email: String(owner.email), accepted: owner.accepted === true }))
      : [],
  };
}

const jsonBody = (method: string, body?: unknown): RequestInit => ({
  method,
  ...(body === undefined ? {} : { body: JSON.stringify(body) }),
});

/** The platform API over a session of the public schema. */
export function createPlatformApi(session: WorkspaceSession): PlatformApi {
  const one = (id: string, tail = "") => `${PARTNERS}${encodeURIComponent(id)}/${tail}`;
  return {
    session,
    partners: {
      async list() {
        const body = await session.json<{ partners: RawPartner[] }>(PARTNERS);
        return (body.partners ?? []).map(toPartner);
      },
      async create(input) {
        const raw = await session.json<RawPartner>(
          PARTNERS,
          jsonBody("POST", {
            name: input.name,
            slug: input.slug ?? "",
            owner_email: input.ownerEmail,
            owner_name: input.ownerName,
          }),
        );
        return { ...toPartner(raw), ownerInvited: true };
      },
      async setActive(id, active) {
        return toPartner(await session.json<RawPartner>(one(id), jsonBody("PATCH", { active })));
      },
      async resendInvitation(id) {
        const raw = await session.json<{ email: string; expires_at: string }>(
          one(id, "resend-invitation/"),
          jsonBody("POST", {}),
        );
        return { email: String(raw.email), expiresAt: String(raw.expires_at), ownerInvited: true };
      },
    },
  };
}

/**
 * The session of the public schema at `baseUrl`. It takes no part in the
 * one-workspace-at-a-time rule, and refuses every path under `/<prefix>/`.
 */
export function publicSession(baseUrl: string, prefix: string, host: Pick<SessionHost, "fetch">): WorkspaceSession {
  const workspaces = joinUrl(baseUrl, `${prefix}/`);
  return new WorkspaceSession("public", baseUrl, {
    fetch: host.fetch,
    activate() {},
    refuses: (url) => isInside(url, workspaces),
  });
}
