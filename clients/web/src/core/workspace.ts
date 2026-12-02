/**
 * The session of ONE workspace: its access token, its user, its refresh.
 *
 * - The access token lives in this object only (memory). It is never written
 *   to storage, never put in a URL and never logged.
 * - The refresh token lives in the workspace's HttpOnly cookie (server option
 *   `REFRESH_COOKIE`, path `/w/<id>/` in path mode). A refresh token that the
 *   server puts in a body is ignored on purpose.
 * - `fetch` adds the bearer token; on a 401 it refreshes once (one refresh
 *   for every call that failed together) and retries, else it signs out.
 * - A session that was logged out or dropped stays out: nothing refreshes it
 *   again until an explicit `redeem`, `verifyMfa` or `restore`.
 * - The token only goes to an address inside `baseUrl` (after `..` and
 *   `%2e%2e` are resolved), never to another workspace.
 */

import { TripaulxApiError } from "./errors";
import { type FetchLike, joinUrl, readJson, requestJson, send, unwrap } from "./http";
import { applyTokens, type TokenBody } from "./tokens";
import type { RedeemResult, VerifyMfaResult, WorkspaceUser } from "./types";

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
}

const AUTH = "/api/auth/";
/** Origin to resolve against when the base is relative (no `location`). */
const RELATIVE = "http://relative.invalid/";

/** Whether `url`, once normalised, is `base` or below it. */
export function isInside(url: string, base: string): boolean {
  try {
    const root = new URL(`${base.replace(/\/+$/, "")}/`, RELATIVE);
    const target = new URL(url, RELATIVE);
    return target.origin === root.origin && target.pathname.startsWith(root.pathname);
  } catch {
    return false;
  }
}

export class WorkspaceSession {
  readonly id: string;
  readonly baseUrl: string;
  #host: SessionHost;
  #access: string | null = null;
  #snapshot: SessionSnapshot = { status: "checking", user: null };
  #staffActor: string | null = null;
  #refreshing: Promise<boolean> | null = null;
  /** Set by `logout`/`drop`: no refresh until an explicit sign-in or restore. */
  #closed = false;
  /** Bumped when the token is dropped: late refreshes are then thrown away. */
  #generation = 0;
  #listeners = new Set<SessionListener>();

  constructor(id: string, baseUrl: string, host: SessionHost) {
    this.id = id;
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.#host = host;
  }

  get user(): WorkspaceUser | null {
    return this.#snapshot.user;
  }

  /** E-mail of the platform staff member using the support account, if any. */
  get staffActor(): string | null {
    return this.#staffActor;
  }

  /** Stable object for `useSyncExternalStore`; replaced on every change. */
  getSnapshot = (): SessionSnapshot => this.#snapshot;

  isSignedIn(): boolean {
    return this.#access !== null;
  }

  onChange(listener: SessionListener): () => void {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  /** Trade an entry pass of the central login for this workspace's tokens. */
  async redeem(enterUrl: string, entryPass: string): Promise<RedeemResult> {
    if (!isInside(enterUrl, this.baseUrl)) {
      // The pass only ever goes to this workspace's own address.
      throw new TripaulxApiError({ status: 0, code: "enter_url_mismatch" });
    }
    const body = await requestJson<TokenBody>(this.#host.fetch, enterUrl, {
      method: "POST",
      body: { entry_pass: entryPass },
    });
    if (body.mfa_required === true) {
      return {
        status: "mfa_required",
        ticket: String(body.ticket),
        mfaMethod: String(body.mfa_method ?? "totp"),
        ...(typeof body.masked_email === "string" ? { maskedEmail: body.masked_email } : {}),
      };
    }
    const user = this.#signIn(body);
    return { status: "ok", user, ...(this.#staffActor ? { staffActor: this.#staffActor } : {}) };
  }

  /** Finish a login that asked for the second factor. */
  async verifyMfa(
    ticket: string,
    code: string,
    opts: { trustDevice?: boolean; deviceLabel?: string } = {},
  ): Promise<VerifyMfaResult> {
    const body = await requestJson<TokenBody>(this.#host.fetch, this.#url("login/verify/"), {
      method: "POST",
      body: {
        ticket,
        code,
        trust_device: opts.trustDevice === true,
        device_label: opts.deviceLabel ?? "",
      },
    });
    const user = this.#signIn(body);
    const result: VerifyMfaResult = { status: "ok", user };
    if (body.recovery_code_used === true) result.recoveryCodeUsed = true;
    if (typeof body.device_token === "string") result.deviceToken = body.device_token;
    return result;
  }

  /** Get a new access token from the refresh cookie. One request at a time. */
  refresh(): Promise<boolean> {
    if (this.#closed) return Promise.resolve(false);
    if (!this.#refreshing) {
      const generation = this.#generation;
      const flight: Promise<boolean> = this.#requestAccess()
        .then((access) => {
          if (generation !== this.#generation) return false;
          if (access === null) {
            this.#signOutLocally();
            return false;
          }
          const wasIn = this.#access !== null;
          this.#access = access;
          this.#host.activate(this);
          this.#set({ status: "signed-in", user: this.#snapshot.user }, wasIn ? "refreshed" : "signed-in");
          return true;
        })
        .finally(() => {
          if (this.#refreshing === flight) this.#refreshing = null;
        });
      this.#refreshing = flight;
    }
    return this.#refreshing;
  }

  /** After a reload: refresh from the cookie and load the user. */
  async restore(): Promise<boolean> {
    this.#closed = false;
    if (!this.isSignedIn() && !(await this.refresh())) return false;
    if (!this.user) await this.me();
    return this.isSignedIn();
  }

  /** The current user (`/api/auth/me/`). */
  async me(): Promise<WorkspaceUser> {
    const user = await unwrap<WorkspaceUser>(await this.fetch(`${AUTH}me/`));
    this.#set({ status: this.#snapshot.status, user }, "user");
    return user;
  }

  /** Authenticated request to this workspace; `path` is relative to its base. */
  async fetch(path: string, init: RequestInit = {}): Promise<Response> {
    const url = this.#resolve(path);
    const call = (token: string | null) => {
      const headers = new Headers(init.headers);
      if (token) headers.set("Authorization", `Bearer ${token}`);
      return send(this.#host.fetch, url, { ...init, headers });
    };
    let token = this.#access;
    if (token === null && this.#snapshot.status !== "signed-out" && (await this.refresh())) {
      token = this.#access;
    }
    const response = await call(token);
    if (response.status !== 401 || token === null) return response;
    if (this.#access !== null && this.#access !== token) return call(this.#access);
    if (await this.refresh()) return call(this.#access);
    return response;
  }

  /** `fetch` that parses JSON and throws {@link TripaulxApiError}. */
  async json<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (init.body !== undefined && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    return unwrap<T>(await this.fetch(path, { ...init, headers }));
  }

  /** Revoke the refresh token on the server and forget everything here. */
  async logout(): Promise<void> {
    let token = this.#access;
    this.#signOutLocally();
    this.#closed = true;
    const post = (access: string) =>
      send(this.#host.fetch, this.#url("logout/"), {
        method: "POST",
        headers: { Authorization: `Bearer ${access}`, "Content-Type": "application/json" },
        body: "{}",
      });
    try {
      let response = token ? await post(token) : null;
      if (response === null || response.status === 401) {
        token = await this.#requestAccess();
        if (token) response = await post(token);
      }
    } catch {
      // Leaving always works locally; the server side is best effort.
    }
  }

  /** Forget the token here without telling the server. */
  drop(): void {
    this.#signOutLocally();
    this.#closed = true;
  }

  #url(path: string): string {
    return joinUrl(this.baseUrl, `${AUTH}${path}`);
  }

  #resolve(path: string): string {
    const absolute = /^[a-z][a-z0-9+.-]*:/i.test(path) || path.startsWith("//");
    const url = absolute ? path : joinUrl(this.baseUrl, path);
    // Never send this workspace's token to another address (`../<other>/`).
    if (!isInside(url, this.baseUrl)) throw new TripaulxApiError({ status: 0, code: "foreign_url" });
    return url;
  }

  /** POST the refresh cookie; the new access token, or null when refused. */
  async #requestAccess(): Promise<string | null> {
    try {
      const response = await send(this.#host.fetch, this.#url("token/refresh/"), {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: "{}",
      });
      const body = (await readJson(response)) as { access?: unknown } | undefined;
      return response.ok && typeof body?.access === "string" ? body.access : null;
    } catch {
      return null;
    }
  }

  #signIn(body: TokenBody): WorkspaceUser {
    const { access, user, staffActor } = applyTokens(body);
    this.#closed = false;
    this.#generation += 1;
    this.#access = access;
    this.#staffActor = staffActor;
    this.#host.activate(this);
    this.#set({ status: "signed-in", user }, "signed-in");
    return user;
  }

  #signOutLocally(): void {
    const wasIn = this.#access !== null || this.#snapshot.status !== "signed-out";
    this.#generation += 1;
    this.#access = null;
    this.#staffActor = null;
    this.#refreshing = null;
    this.#set({ status: "signed-out", user: null }, wasIn ? "signed-out" : null);
  }

  #set(snapshot: SessionSnapshot, type: SessionEvent["type"] | null): void {
    this.#snapshot = snapshot;
    if (type === null) return;
    for (const listener of [...this.#listeners]) listener({ type, session: this });
  }
}
