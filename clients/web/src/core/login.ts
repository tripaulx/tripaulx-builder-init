/**
 * The central login as a state machine, with no framework.
 *
 * e-mail -> code -> workspaces -> (unlock | invitation) -> entering -> (mfa) -> done.
 * React reads it through `useCentralLogin`; anything else can `subscribe`.
 * Every action is a no-op while another one runs (`busy`), so a double click
 * never sends two requests.
 */

import type { TripaulxClient } from "./client";
import { TripaulxApiError } from "./errors";
import { type LoginState, backPatch, maskEmail } from "./login-state";
import { LoginStore, type LoginStoreOptions } from "./login-store";
import { signOutEverywhere } from "./sign-out";
import type { CentralWorkspace, InvitationAcceptInput } from "./types";
import type { WorkspaceSession } from "./workspace";
import { enterWorkspace } from "./login-enter";
import { obtainAssertion } from "./login-passkey";
import { type PasskeyPrefetch, createPasskeyPrefetch, getAssertion, passkeySupported } from "./webauthn";

export interface CentralLoginOptions extends LoginStoreOptions {
  /** Enter at once when the e-mail has exactly one workspace. Default false. */
  autoChooseSingle?: boolean;
}

export class CentralLoginController extends LoginStore {
  #client: TripaulxClient;
  #options: CentralLoginOptions;
  #ticket: string | null = null;
  #prefetch: PasskeyPrefetch | null = null;
  #restored = false;
  #codeRequired = false; // a trusted device's session cannot accept an invitation
  #retry: { id: string; input: InvitationAcceptInput } | null = null; // accept again once the code is in
  #unwatch: (() => void) | null = null; // watches the session reached at `done`

  constructor(client: TripaulxClient, options: CentralLoginOptions = {}) {
    super(options);
    this.#client = client;
    this.#options = options;
  }

  /** Pick up a central session that survived a reload (cookie mode). Once. */
  async restore(): Promise<void> {
    if (this.#restored || this.state.step !== "email" || this.state.busy) return;
    this.#restored = true;
    await this.run(async () => {
      try {
        await this.#opened(await this.#client.central.workspaces());
      } catch (error) {
        if (!(error instanceof TripaulxApiError) || error.status !== 401) throw error;
      }
    });
  }

  /** Read the list of the central session again (e.g. before a switch). */
  loadWorkspaces = (): Promise<void> =>
    this.run(async () => {
      this.#updated(await this.#client.central.workspaces());
      if (this.state.step === "email") this.set({ step: "workspaces" });
    });

  submitEmail = (email: string): Promise<void> =>
    this.run(async () => {
      const address = email.trim();
      this.set({ email: address, maskedEmail: maskEmail(address) });
      await this.#start(address, this.#client.deviceTokens.get());
    });

  submitCode = (code: string, opts: { trustDevice?: boolean } = {}): Promise<void> =>
    this.run(async () => {
      if (!this.#ticket) return this.set({ step: "email" });
      const proven = await this.#client.central.code(this.#ticket, code, opts);
      this.#ticket = null;
      this.#codeRequired = false;
      if (proven.deviceToken) this.#client.deviceTokens.set(proven.deviceToken, proven.deviceTokenMaxAge);
      const retry = this.#retry;
      this.#retry = null;
      const again = retry && proven.workspaces.find((item) => item.id === retry.id && item.invitation);
      if (!retry || !again) return this.#opened(proven.workspaces);
      // The code asked by `code_required` is in: accept what the person already typed.
      this.set({ step: "invitation", workspaces: proven.workspaces, selected: again, resendAt: null });
      return this.#accept(again, retry.input);
    });

  resendCode = (): Promise<void> =>
    this.run(async () => {
      if (this.state.step !== "code" || (this.state.resendAt ?? 0) > this.now()) return;
      await this.#start(this.state.email, null);
    });

  chooseWorkspace = (workspaceId: string): Promise<void> =>
    this.run(async () => {
      const selected = this.state.workspaces.find((item) => item.id === workspaceId) ?? null;
      if (!selected) throw new TripaulxApiError({ status: 404, code: "unknown_workspace" });
      return this.#select(selected);
    });

  /**
   * Accept the selected invitation (step `invitation`), then enter its workspace.
   * A session a trusted device opened answers `code_required`: back to the code
   * step, with a code sent even though the device is trusted; once the code is
   * in, the same input is sent again (kept in memory only, never in the state).
   */
  acceptInvitation = (input: InvitationAcceptInput): Promise<void> =>
    this.run(async () => {
      const selected = this.state.selected;
      if (!selected?.invitation) return this.set({ step: "workspaces" });
      return this.#accept(selected, input);
    });

  unlockWithPassword = (password: string): Promise<void> =>
    this.run(async () => {
      const selected = this.state.selected;
      if (!selected) return this.set({ step: "workspaces" });
      this.#updated(await this.#client.central.password(selected.id, password));
      await this.#enter(this.state.selected ?? selected);
    });

  /**
   * Unlock with a passkey. Call it straight from the click handler: the
   * ceremony starts before the first `await` (see `getAssertion`).
   */
  unlockWithPasskey = (signal?: AbortSignal): Promise<void> => {
    const selected = this.state.selected;
    const options = this.state.busy ? null : (this.#prefetch?.take() ?? null);
    const ceremony = options ? getAssertion(options, signal) : null;
    ceremony?.catch(() => undefined);
    return this.run(async () => {
      if (!selected) return this.set({ step: "workspaces" });
      if (!ceremony && !passkeySupported()) return this.set({ passkeyError: "unsupported" });
      const outcome = await obtainAssertion(this.#client.central, selected.id, ceremony, signal);
      if ("failed" in outcome) {
        this.set({ passkeyError: outcome.failed });
        void this.#prefetch?.prefetch();
        return;
      }
      try {
        this.#updated(await this.#client.central.passkeyVerify(selected.id, outcome.assertion));
      } catch (error) {
        void this.#prefetch?.prefetch();
        throw error;
      }
      await this.#enter(this.state.selected ?? selected);
    });
  };

  submitMfa = (code: string, opts: { trustDevice?: boolean; deviceLabel?: string } = {}): Promise<void> =>
    this.run(async () => {
      const { mfa, session } = this.state;
      if (!mfa || !session) return this.set({ step: "workspaces" });
      try {
        await session.verifyMfa(mfa.ticket, code, opts);
      } catch (error) {
        if (error instanceof TripaulxApiError && error.code === "ticket_expired") {
          this.set({ step: "workspaces", mfa: null, session: null });
        }
        throw error;
      }
      this.set({ step: "done", mfa: null });
      this.#watch(session);
    });

  /** One step back; the server state is left alone. */
  back = (): void => {
    const patch = this.state.busy ? null : backPatch(this.state.step);
    if (!patch) return;
    if (this.state.step === "code") {
      this.#ticket = null;
      this.#retry = null;
    }
    if (patch.step === "workspaces") this.#prefetch?.clear();
    this.set(patch);
  };

  /** Start over on this page (nothing is sent to the server). */
  reset = (): void => {
    this.#watch(null);
    this.#ticket = null;
    this.#codeRequired = false;
    this.#retry = null;
    this.#prefetch?.clear();
    this.#prefetch = null;
    this.clear();
  };

  /** Log out every workspace this browser may hold (see `sign-out.ts`), end the central session, start over. */
  signOut = async (): Promise<void> => {
    this.#watch(null);
    await signOutEverywhere(this.#client, this.state);
    this.reset();
  };

  /** Prefetch the passkey options of the selected workspace (see `prefetch.ts`). */
  prefetchPasskey = (): Promise<void> => this.#prefetch?.prefetch() ?? Promise.resolve();

  async #enter(selected: CentralWorkspace): Promise<void> {
    this.set({ step: "entering", selected });
    let outcome;
    try {
      outcome = await enterWorkspace(this.#client, selected);
    } catch (error) {
      this.set({ step: "workspaces" });
      throw error;
    }
    if (outcome.kind === "locked") {
      // Expected (the unlock ended on the server): ask again, no error.
      const locked = { ...selected, unlocked: false };
      this.#updated(this.state.workspaces.map((item) => (item.id === selected.id ? locked : item)));
      return this.#toUnlock(locked);
    }
    if (outcome.kind === "mfa") return this.set({ step: "mfa", mfa: outcome.mfa, session: outcome.session });
    this.#prefetch?.clear();
    this.set({ step: "done", session: outcome.session });
    this.#watch(outcome.session);
  }

  /** Ask for a code (or open a trusted device's session, unless a code is required). */
  async #start(email: string, deviceToken: string | null): Promise<void> {
    const opts = this.#codeRequired ? { requireCode: true } : { deviceToken };
    const started = await this.#client.central.start(email, opts);
    if (started.kind === "session") return this.#opened(started.workspaces);
    this.#ticket = started.ticket;
    this.set({ step: "code", resendAt: this.now() + started.resendIn * 1000 });
  }

  /** When the session reached at `done` ends (refresh refused, logout), back to `workspaces`: no screen loops on it. */
  #watch(session: WorkspaceSession | null): void {
    this.#unwatch?.();
    this.#unwatch =
      session?.onChange((event) => {
        if (event.type !== "signed-out" || this.state.step !== "done" || this.state.session !== session) return;
        this.#watch(null);
        this.set({ step: "workspaces", selected: null, session: null });
      }) ?? null;
  }

  #toUnlock(selected: CentralWorkspace): void {
    this.#prefetch?.clear();
    this.#prefetch = null;
    if (selected.passkey && passkeySupported()) {
      const central = this.#client.central;
      this.#prefetch = createPasskeyPrefetch(() => central.passkeyOptions(selected.id), { now: () => this.now() });
      void this.#prefetch.prefetch();
    }
    this.set({ step: "unlock", selected });
  }

  async #accept(selected: CentralWorkspace, input: InvitationAcceptInput): Promise<void> {
    try {
      this.#updated(await this.#client.central.acceptInvitation(selected.id, input));
    } catch (error) {
      if (!(error instanceof TripaulxApiError) || error.code !== "code_required") throw error;
      this.#codeRequired = true;
      this.#retry = this.state.email ? { id: selected.id, input } : null;
      return this.state.email ? this.#start(this.state.email, null) : this.set({ step: "email" });
    }
    await this.#enter(this.state.selected ?? selected);
  }

  async #opened(workspaces: CentralWorkspace[]): Promise<void> {
    this.#ticket = null;
    this.set({ step: "workspaces", workspaces, selected: null, resendAt: null });
    const only = workspaces.length === 1 ? workspaces[0] : undefined;
    if (this.#options.autoChooseSingle && only) return this.#select(only);
  }

  async #select(selected: CentralWorkspace): Promise<void> {
    this.set({ selected });
    if (selected.invitation) return this.set({ step: "invitation" });
    if (selected.unlocked) return this.#enter(selected);
    this.#toUnlock(selected);
  }

  #updated(workspaces: CentralWorkspace[]): void {
    const id = this.state.selected?.id;
    this.set({ workspaces, selected: workspaces.find((item) => item.id === id) ?? this.state.selected });
  }

  protected override failed(patch: Partial<LoginState>): void {
    if (patch.step === "email") this.#ticket = null;
  }
}
