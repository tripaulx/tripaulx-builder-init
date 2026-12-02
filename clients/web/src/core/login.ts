/**
 * The central login as a state machine, with no framework.
 *
 * e-mail -> code -> workspaces -> (unlock) -> entering -> (mfa) -> done.
 * React reads it through `useCentralLogin`; anything else can `subscribe`.
 * Every action is a no-op while another one runs (`busy`), so a double click
 * never sends two requests.
 */

import type { TripaulxClient } from "./client";
import { TripaulxApiError } from "./errors";
import { INITIAL_STATE, type LoginState, backPatch, failurePatch, maskEmail } from "./login-state";
import { signOutEverywhere } from "./sign-out";
import type { CentralWorkspace } from "./types";
import type { WorkspaceSession } from "./workspace";
import { obtainAssertion } from "./login-passkey";
import { type PasskeyPrefetch, createPasskeyPrefetch, getAssertion, passkeySupported } from "./webauthn";

export interface CentralLoginOptions {
  /** Enter at once when the e-mail has exactly one workspace. Default false. */
  autoChooseSingle?: boolean;
  /** Seconds of lockout to assume when the server gives no Retry-After. */
  defaultLockSeconds?: number;
  now?: () => number;
}

type Listener = () => void;

export class CentralLoginController {
  #client: TripaulxClient;
  #options: CentralLoginOptions;
  #state: LoginState = INITIAL_STATE;
  #listeners = new Set<Listener>();
  #ticket: string | null = null;
  #prefetch: PasskeyPrefetch | null = null;
  #restored = false;
  #unwatch: (() => void) | null = null; // watches the session reached at `done`

  constructor(client: TripaulxClient, options: CentralLoginOptions = {}) {
    this.#client = client;
    this.#options = options;
  }

  getState = (): LoginState => this.#state;

  subscribe = (listener: Listener): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  /** Pick up a central session that survived a reload (cookie mode). Once. */
  async restore(): Promise<void> {
    if (this.#restored || this.#state.step !== "email" || this.#state.busy) return;
    this.#restored = true;
    await this.#run(async () => {
      try {
        await this.#opened(await this.#client.central.workspaces());
      } catch (error) {
        if (!(error instanceof TripaulxApiError) || error.status !== 401) throw error;
      }
    });
  }

  /** Read the list of the central session again (e.g. before a switch). */
  loadWorkspaces = (): Promise<void> =>
    this.#run(async () => {
      this.#updated(await this.#client.central.workspaces());
      if (this.#state.step === "email") this.#set({ step: "workspaces" });
    });

  submitEmail = (email: string): Promise<void> =>
    this.#run(async () => {
      const address = email.trim();
      this.#set({ email: address, maskedEmail: maskEmail(address) });
      const deviceToken = this.#client.deviceTokens.get();
      const started = await this.#client.central.start(address, { deviceToken });
      if (started.kind === "session") return this.#opened(started.workspaces);
      this.#ticket = started.ticket;
      this.#set({ step: "code", resendAt: this.#now() + started.resendIn * 1000 });
    });

  submitCode = (code: string, opts: { trustDevice?: boolean } = {}): Promise<void> =>
    this.#run(async () => {
      if (!this.#ticket) return this.#set({ step: "email" });
      const proven = await this.#client.central.code(this.#ticket, code, opts);
      this.#ticket = null;
      if (proven.deviceToken) this.#client.deviceTokens.set(proven.deviceToken, proven.deviceTokenMaxAge);
      return this.#opened(proven.workspaces);
    });

  resendCode = (): Promise<void> =>
    this.#run(async () => {
      if (this.#state.step !== "code" || (this.#state.resendAt ?? 0) > this.#now()) return;
      const started = await this.#client.central.start(this.#state.email);
      if (started.kind === "session") return this.#opened(started.workspaces);
      this.#ticket = started.ticket;
      this.#set({ resendAt: this.#now() + started.resendIn * 1000 });
    });

  chooseWorkspace = (workspaceId: string): Promise<void> =>
    this.#run(async () => {
      const selected = this.#state.workspaces.find((item) => item.id === workspaceId) ?? null;
      if (!selected) throw new TripaulxApiError({ status: 404, code: "unknown_workspace" });
      this.#set({ selected });
      if (selected.unlocked) return this.#enter(selected);
      this.#toUnlock(selected);
    });

  unlockWithPassword = (password: string): Promise<void> =>
    this.#run(async () => {
      const selected = this.#state.selected;
      if (!selected) return this.#set({ step: "workspaces" });
      this.#updated(await this.#client.central.password(selected.id, password));
      await this.#enter(this.#state.selected ?? selected);
    });

  /**
   * Unlock with a passkey. Call it straight from the click handler: the
   * ceremony starts before the first `await` (see `getAssertion`).
   */
  unlockWithPasskey = (signal?: AbortSignal): Promise<void> => {
    const selected = this.#state.selected;
    const options = this.#state.busy ? null : (this.#prefetch?.take() ?? null);
    const ceremony = options ? getAssertion(options, signal) : null;
    ceremony?.catch(() => undefined);
    return this.#run(async () => {
      if (!selected) return this.#set({ step: "workspaces" });
      if (!ceremony && !passkeySupported()) return this.#set({ passkeyError: "unsupported" });
      const outcome = await obtainAssertion(this.#client.central, selected.id, ceremony, signal);
      if ("failed" in outcome) {
        this.#set({ passkeyError: outcome.failed });
        void this.#prefetch?.prefetch();
        return;
      }
      try {
        this.#updated(await this.#client.central.passkeyVerify(selected.id, outcome.assertion));
      } catch (error) {
        void this.#prefetch?.prefetch();
        throw error;
      }
      await this.#enter(this.#state.selected ?? selected);
    });
  };

  submitMfa = (code: string, opts: { trustDevice?: boolean; deviceLabel?: string } = {}): Promise<void> =>
    this.#run(async () => {
      const { mfa, session } = this.#state;
      if (!mfa || !session) return this.#set({ step: "workspaces" });
      try {
        await session.verifyMfa(mfa.ticket, code, opts);
      } catch (error) {
        if (error instanceof TripaulxApiError && error.code === "ticket_expired") {
          this.#set({ step: "workspaces", mfa: null, session: null });
        }
        throw error;
      }
      this.#set({ step: "done", mfa: null });
      this.#watch(session);
    });

  /** One step back; the server state is left alone. */
  back = (): void => {
    const patch = this.#state.busy ? null : backPatch(this.#state.step);
    if (!patch) return;
    if (this.#state.step === "code") this.#ticket = null;
    if (patch.step === "workspaces") this.#prefetch?.clear();
    this.#set(patch);
  };

  /** Start over on this page (nothing is sent to the server). */
  reset = (): void => {
    this.#watch(null);
    this.#ticket = null;
    this.#prefetch?.clear();
    this.#prefetch = null;
    this.#state = INITIAL_STATE;
    this.#emit();
  };

  /** Log out every workspace this browser may hold (see `sign-out.ts`), end the central session, start over. */
  signOut = async (): Promise<void> => {
    this.#watch(null);
    await signOutEverywhere(this.#client, this.#state);
    this.reset();
  };

  /** Prefetch the passkey options of the selected workspace (see `prefetch.ts`). */
  prefetchPasskey = (): Promise<void> => this.#prefetch?.prefetch() ?? Promise.resolve();

  async #enter(selected: CentralWorkspace): Promise<void> {
    this.#set({ step: "entering", selected });
    let pass;
    try {
      pass = await this.#client.central.enter(selected.id);
    } catch (error) {
      if (error instanceof TripaulxApiError && error.code === "password_required") {
        // Expected (the unlock ended on the server): ask again, no error.
        const locked = { ...selected, unlocked: false };
        this.#updated(this.#state.workspaces.map((item) => (item.id === selected.id ? locked : item)));
        return this.#toUnlock(locked);
      }
      this.#set({ step: "workspaces" });
      throw error;
    }
    const session = this.#client.workspace(selected.id, { url: selected.url });
    try {
      const result = await session.redeem(pass.enterUrl, pass.entryPass);
      if (result.status === "mfa_required") {
        const { status: _status, ...mfa } = result;
        return this.#set({ step: "mfa", mfa, session });
      }
    } catch (error) {
      this.#set({ step: "workspaces" });
      throw error;
    }
    this.#prefetch?.clear();
    this.#set({ step: "done", session });
    this.#watch(session);
  }

  /** When the session reached at `done` ends (refresh refused, logout), back to `workspaces`: no screen loops on it. */
  #watch(session: WorkspaceSession | null): void {
    this.#unwatch?.();
    this.#unwatch =
      session?.onChange((event) => {
        if (event.type !== "signed-out" || this.#state.step !== "done" || this.#state.session !== session) return;
        this.#watch(null);
        this.#set({ step: "workspaces", selected: null, session: null });
      }) ?? null;
  }

  #toUnlock(selected: CentralWorkspace): void {
    this.#prefetch?.clear();
    this.#prefetch = null;
    if (selected.passkey && passkeySupported()) {
      const central = this.#client.central;
      this.#prefetch = createPasskeyPrefetch(() => central.passkeyOptions(selected.id), { now: () => this.#now() });
      void this.#prefetch.prefetch();
    }
    this.#set({ step: "unlock", selected });
  }

  async #opened(workspaces: CentralWorkspace[]): Promise<void> {
    this.#ticket = null;
    this.#set({ step: "workspaces", workspaces, selected: null, resendAt: null });
    const only = workspaces.length === 1 ? workspaces[0] : undefined;
    if (this.#options.autoChooseSingle && only) {
      this.#set({ selected: only });
      if (only.unlocked) return this.#enter(only);
      this.#toUnlock(only);
    }
  }

  #updated(workspaces: CentralWorkspace[]): void {
    const id = this.#state.selected?.id;
    this.#set({ workspaces, selected: workspaces.find((item) => item.id === id) ?? this.#state.selected });
  }

  async #run(action: () => Promise<void>): Promise<void> {
    if (this.#state.busy) return;
    this.#set({ busy: true, error: null, passkeyError: null });
    try {
      await action();
      this.#set({ lockedUntil: undefined });
    } catch (error) {
      this.#fail(error);
    } finally {
      this.#set({ busy: false });
    }
  }

  #fail(error: unknown): void {
    const patch = failurePatch(error, this.#now(), this.#options.defaultLockSeconds);
    if (patch.step === "email") this.#ticket = null;
    this.#set(patch);
  }

  #now(): number {
    return (this.#options.now ?? Date.now)();
  }

  #set(patch: Partial<LoginState>): void {
    this.#state = { ...this.#state, ...patch };
    this.#emit();
  }

  #emit(): void {
    for (const listener of [...this.#listeners]) listener();
  }
}
