/**
 * The entry point: one client per page, bound to the backend's public host.
 *
 * It owns the central API and the workspace sessions, and enforces the rule
 * that only ONE workspace holds an access token at a time: when a session
 * signs in, the previous one is logged out (its refresh token revoked on the
 * server) and forgotten here.
 */

import { type CentralApi, createCentralApi } from "./central";
import { type DeviceTokenStore, memoryDeviceTokenStore } from "./device-store";
import { type FetchLike, joinUrl, requestJson } from "./http";
import { createPlatformApi, type PlatformApi, publicSession } from "./platform";
import type { AuthConfig } from "./types";
import { WorkspaceSession } from "./workspace";

export interface TripaulxClientOptions {
  /** Origin (and optional path) of the backend. Default: the page origin. */
  baseUrl?: string;
  /** Path prefix of path-routed workspaces (`WORKSPACE_PATH_PREFIX`). */
  pathPrefix?: string;
  /** Address of a workspace when none is given; default `<baseUrl>/<prefix>/<id>`. */
  workspaceUrl?: (id: string) => string;
  /** Where the trusted-browser token is kept. Default: memory only. */
  deviceTokens?: DeviceTokenStore;
  /** The `fetch` to use (tests, SSR). Default: the global one. */
  fetch?: FetchLike;
}

export interface TripaulxClient {
  readonly baseUrl: string;
  readonly central: CentralApi;
  readonly deviceTokens: DeviceTokenStore;
  /** Platform staff on the public schema (created on first use). */
  readonly platform: PlatformApi;
  /** The session of a workspace; pass `url` (from the central list) outside path mode. */
  workspace(id: string, opts?: { url?: string }): WorkspaceSession;
  /** The session holding the access token now, if any. */
  active(): WorkspaceSession | null;
  config(): Promise<AuthConfig>;
}

interface RawConfig {
  [key: string]: unknown;
}

function defaultBaseUrl(): string {
  return typeof location !== "undefined" && location.origin && location.origin !== "null" ? location.origin : "";
}

function invitationConfig(raw: RawConfig): Pick<AuthConfig, "invitationMode" | "invitationFields"> {
  const fields = raw.invitation_fields as Record<string, unknown> | undefined;
  if (typeof raw.invitation_mode !== "string") return {};
  const names = (key: string) => (Array.isArray(fields?.[key]) ? (fields[key] as unknown[]).map(String) : []);
  return {
    invitationMode: raw.invitation_mode,
    invitationFields: { required: names("required"), optional: names("optional") },
  };
}

function toConfig(raw: RawConfig): AuthConfig {
  const bool = (key: string) => raw[key] === true;
  const text = (key: string) => (typeof raw[key] === "string" ? (raw[key] as string) : "");
  const optional = (key: string) => (typeof raw[key] === "boolean" ? (raw[key] as boolean) : undefined);
  const profiles = Array.isArray(raw.registration_profiles) ? raw.registration_profiles : [];
  return {
    signupEnabled: bool("signup_enabled"),
    registrationEnabled: bool("registration_enabled"),
    registrationProfiles: profiles.map((item: Record<string, unknown>) => ({
      key: String(item.key),
      required: Array.isArray(item.required) ? item.required.map(String) : [],
      optional: Array.isArray(item.optional) ? item.optional.map(String) : [],
    })),
    registrationFields: Array.isArray(raw.registration_fields) ? raw.registration_fields.map(String) : [],
    emailVerificationRequired: bool("email_verification_required"),
    emailAvailable: bool("email_available"),
    mfaPolicy: text("mfa_policy"),
    baseDomain: text("base_domain"),
    workspaceOriginTemplate: text("workspace_origin_template"),
    workspaceRouting: text("workspace_routing") || "subdomain",
    workspaceUrlTemplate: text("workspace_url_template"),
    centralLoginEnabled: optional("central_login_enabled"),
    centralSessionCookie: optional("central_session_cookie"),
    refreshCookie: optional("refresh_cookie"),
    ...invitationConfig(raw),
  };
}

export function createTripaulxClient(options: TripaulxClientOptions = {}): TripaulxClient {
  const baseUrl = (options.baseUrl ?? defaultBaseUrl()).replace(/\/+$/, "");
  const prefix = (options.pathPrefix ?? "w").replace(/^\/+|\/+$/g, "");
  const fetchImpl: FetchLike = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
  const sessions = new Map<string, WorkspaceSession>();
  let current: WorkspaceSession | null = null;
  let platform: PlatformApi | null = null;

  const host = {
    fetch: fetchImpl,
    activate(session: WorkspaceSession) {
      if (current === session) return;
      const previous = current;
      current = session;
      // Fire and forget: the previous token is already gone from memory.
      if (previous) void previous.logout();
    },
  };

  const urlOf = (id: string) =>
    options.workspaceUrl ? options.workspaceUrl(id) : joinUrl(baseUrl, `${prefix}/${encodeURIComponent(id)}`);

  return {
    baseUrl,
    central: createCentralApi({ baseUrl, fetch: fetchImpl }),
    deviceTokens: options.deviceTokens ?? memoryDeviceTokenStore(),
    get platform() {
      platform ??= createPlatformApi(publicSession(baseUrl, prefix, { fetch: fetchImpl }));
      return platform;
    },
    workspace(id, opts = {}) {
      const known = sessions.get(id);
      // Without an explicit url, the session already known keeps its address.
      if (known && !opts.url) return known;
      const url = (opts.url ?? urlOf(id)).replace(/\/+$/, "");
      if (known && known.baseUrl === url) return known;
      if (known) {
        known.drop();
        if (current === known) current = null;
      }
      const session = new WorkspaceSession(id, url, host);
      sessions.set(id, session);
      return session;
    },
    active: () => (current && current.isSignedIn() ? current : null),
    async config() {
      return toConfig(await requestJson<RawConfig>(fetchImpl, joinUrl(baseUrl, "/api/auth/config/")));
    },
  };
}
