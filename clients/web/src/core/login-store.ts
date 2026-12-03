/**
 * The state store under the central login controller: the current state,
 * its listeners, and `run`, which makes every action a no-op while another
 * one runs (`busy`) and turns a refusal into state (see `failurePatch`).
 */
import { INITIAL_STATE, type LoginState, failurePatch } from "./login-state";

type Listener = () => void;

export interface LoginStoreOptions {
  /** Seconds of lockout to assume when the server gives no Retry-After. */
  defaultLockSeconds?: number;
  now?: () => number;
}

export class LoginStore {
  #state: LoginState = INITIAL_STATE;
  #listeners = new Set<Listener>();
  #options: LoginStoreOptions;

  constructor(options: LoginStoreOptions = {}) {
    this.#options = options;
  }

  getState = (): LoginState => this.#state;

  subscribe = (listener: Listener): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  protected get state(): LoginState {
    return this.#state;
  }

  protected now(): number {
    return (this.#options.now ?? Date.now)();
  }

  protected set(patch: Partial<LoginState>): void {
    this.#state = { ...this.#state, ...patch };
    for (const listener of [...this.#listeners]) listener();
  }

  /** Back to the first step (nothing is sent to the server). */
  protected clear(): void {
    this.#state = INITIAL_STATE;
    this.set({});
  }

  /** Called with the patch of a refusal before it is applied. */
  protected failed(_patch: Partial<LoginState>): void {}

  protected async run(action: () => Promise<void>): Promise<void> {
    if (this.#state.busy) return;
    this.set({ busy: true, error: null, passkeyError: null });
    try {
      await action();
      this.set({ lockedUntil: undefined });
    } catch (error) {
      const patch = failurePatch(error, this.now(), this.#options.defaultLockSeconds);
      this.failed(patch);
      this.set(patch);
    } finally {
      this.set({ busy: false });
    }
  }
}
