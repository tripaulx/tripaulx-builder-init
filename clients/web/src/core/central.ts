/**
 * The central login of the public schema (`/api/central/`).
 *
 * The central session is the proof that this browser read a code sent to the
 * e-mail. With `CENTRAL_SESSION_COOKIE` on, the server keeps it in an HttpOnly
 * cookie and the body never carries it. Otherwise the body carries `session`
 * and the kit keeps it IN MEMORY only (never in storage) and sends it in the
 * `X-Central-Session` header: a reload then starts over at the e-mail.
 */

import { TripaulxApiError } from "./errors";
import { type FetchLike, joinUrl, requestJson } from "./http";
import type {
  CentralWorkspace,
  CodeResult,
  InvitationAcceptInput,
  EntryPass,
  PasskeyOptionsResult,
  RequestOptionsJSON,
  StartResult,
} from "./types";

export const CENTRAL_SESSION_HEADER = "X-Central-Session";

export interface CentralApi {
  /** `requireCode` ignores any trusted device: a code is always sent (after `code_required`). */
  start(email: string, opts?: { deviceToken?: string | null; requireCode?: boolean }): Promise<StartResult>;
  code(ticket: string, code: string, opts?: { trustDevice?: boolean }): Promise<CodeResult>;
  workspaces(): Promise<CentralWorkspace[]>;
  password(workspaceId: string, password: string): Promise<CentralWorkspace[]>;
  passkeyOptions(workspaceId: string): Promise<PasskeyOptionsResult>;
  passkeyVerify(workspaceId: string, credentialJSON: Record<string, unknown>): Promise<CentralWorkspace[]>;
  /** Create the account of an invitation entry; it comes back unlocked (then `enter`). */
  acceptInvitation(workspaceId: string, input: InvitationAcceptInput): Promise<CentralWorkspace[]>;
  enter(workspaceId: string): Promise<EntryPass>;
  forget(): Promise<void>;
  forgetDevice(token: string): Promise<void>;
  /** Whether a central session is believed to be open in this page. */
  hasSession(): boolean;
}

interface RawWorkspace {
  id: string;
  name: string;
  url: string;
  unlocked: boolean;
  passkey?: boolean;
  role?: string;
  invitation?: { expires_at?: string; full_name?: string } | null;
}

interface RawOpened {
  session?: string;
  expires_in: number;
  workspaces: RawWorkspace[];
  device_token?: string;
  device_token_max_age?: number;
}

function toWorkspace(raw: RawWorkspace): CentralWorkspace {
  const found: CentralWorkspace = {
    id: String(raw.id),
    name: String(raw.name),
    url: String(raw.url).replace(/\/+$/, ""),
    unlocked: raw.unlocked === true,
    passkey: raw.passkey === true,
  };
  if (typeof raw.role === "string" && raw.role) found.role = raw.role;
  if (raw.invitation && typeof raw.invitation === "object") {
    found.invitation = { expiresAt: String(raw.invitation.expires_at ?? ""), fullName: String(raw.invitation.full_name ?? "") };
  }
  return found;
}

function toWorkspaces(body: { workspaces?: RawWorkspace[] } | undefined): CentralWorkspace[] {
  return (body?.workspaces ?? []).map(toWorkspace);
}

/** Create the central API bound to `baseUrl` (the public host). */
export function createCentralApi(config: { baseUrl: string; fetch: FetchLike }): CentralApi {
  let token: string | null = null;
  let open = false;
  const url = (path: string) => joinUrl(config.baseUrl, `/api/central/${path}`);

  const headers = (): HeadersInit => (token ? { [CENTRAL_SESSION_HEADER]: token } : {});

  const opened = (body: RawOpened) => {
    token = typeof body.session === "string" && body.session ? body.session : null;
    open = true;
  };

  const forgetLocally = () => {
    token = null;
    open = false;
  };

  /** Call a step that needs the session; a dead session is forgotten. */
  async function withSession<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
    try {
      return await requestJson<T>(config.fetch, url(path), { method, body, headers: headers() });
    } catch (error) {
      if (error instanceof TripaulxApiError && error.code === "session_expired") forgetLocally();
      throw error;
    }
  }

  return {
    async start(email, opts = {}) {
      const body: Record<string, unknown> = { email };
      if (opts.requireCode) body.require_code = true;
      else if (opts.deviceToken) body.device_token = opts.deviceToken;
      const answer = await requestJson<RawOpened & { ticket?: string; resend_in?: number }>(
        config.fetch,
        url("start/"),
        { method: "POST", body },
      );
      if (typeof answer.ticket === "string") {
        return {
          kind: "code",
          ticket: answer.ticket,
          expiresIn: Number(answer.expires_in) || 0,
          resendIn: Number(answer.resend_in) || 0,
        };
      }
      opened(answer);
      return { kind: "session", expiresIn: Number(answer.expires_in) || 0, workspaces: toWorkspaces(answer) };
    },

    async code(ticket, code, opts = {}) {
      const answer = await requestJson<RawOpened>(config.fetch, url("code/"), {
        method: "POST",
        body: { ticket, code, trust_device: opts.trustDevice === true },
      });
      opened(answer);
      const result: CodeResult = { expiresIn: Number(answer.expires_in) || 0, workspaces: toWorkspaces(answer) };
      if (typeof answer.device_token === "string") {
        result.deviceToken = answer.device_token;
        result.deviceTokenMaxAge = Number(answer.device_token_max_age) || undefined;
      }
      return result;
    },

    async workspaces() {
      const found = toWorkspaces(await withSession<{ workspaces: RawWorkspace[] }>("workspaces/", undefined, "GET"));
      open = true;
      return found;
    },

    async password(workspaceId, password) {
      return toWorkspaces(await withSession("password/", { workspace: workspaceId, password }));
    },

    async passkeyOptions(workspaceId) {
      const answer = await withSession<{ options: RequestOptionsJSON; expires_in: number }>(
        "passkey/options/",
        { workspace: workspaceId },
      );
      return { options: answer.options, expiresIn: Number(answer.expires_in) || 0 };
    },

    async passkeyVerify(workspaceId, credentialJSON) {
      return toWorkspaces(
        await withSession("passkey/verify/", { workspace: workspaceId, credential: credentialJSON }),
      );
    },

    async acceptInvitation(workspaceId, input) {
      const body = {
        ...input.fields,
        workspace: workspaceId,
        full_name: input.fullName,
        password: input.password,
        password_confirm: input.passwordConfirm,
      };
      return toWorkspaces(await withSession("invitations/accept/", body));
    },

    async enter(workspaceId) {
      const answer = await withSession<{ entry_pass: string; enter_url: string; expires_in: number }>(
        "enter/",
        { workspace: workspaceId },
      );
      return {
        entryPass: answer.entry_pass,
        enterUrl: answer.enter_url,
        expiresIn: Number(answer.expires_in) || 0,
      };
    },

    async forget() {
      try {
        await withSession<void>("forget/");
      } catch (error) {
        // No session left on the server is the goal of this call.
        if (!(error instanceof TripaulxApiError) || error.status !== 401) throw error;
      } finally {
        forgetLocally();
      }
    },

    async forgetDevice(deviceToken) {
      await requestJson<void>(config.fetch, url("devices/forget/"), {
        method: "POST",
        body: { device_token: deviceToken },
      });
    },

    hasSession: () => open,
  };
}
