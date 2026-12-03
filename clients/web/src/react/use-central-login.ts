/** The central login screens' hook: state, countdowns and actions. */

import { useEffect, useMemo, useSyncExternalStore } from "react";

import type { TripaulxApiError } from "../core/errors";
import type { LoginStep } from "../core/login-state";
import type { CentralWorkspace, InvitationAcceptInput, MfaChallenge } from "../core/types";
import type { WebAuthnErrorKind } from "../core/webauthn";
import type { WorkspaceSession } from "../core/workspace";
import { useCentralLoginController } from "./provider";
import { useCountdown } from "./use-countdown";

export interface CentralLoginActions {
  submitEmail(email: string): Promise<void>;
  submitCode(code: string, opts?: { trustDevice?: boolean }): Promise<void>;
  resendCode(): Promise<void>;
  chooseWorkspace(workspaceId: string): Promise<void>;
  unlockWithPassword(password: string): Promise<void>;
  /** At the `invitation` step: create the account, then enter. */
  acceptInvitation(input: InvitationAcceptInput): Promise<void>;
  /** Call it directly from the click handler (Safari user gesture). */
  unlockWithPasskey(signal?: AbortSignal): Promise<void>;
  submitMfa(code: string, opts?: { trustDevice?: boolean; deviceLabel?: string }): Promise<void>;
  back(): void;
  reset(): void;
  signOut(): Promise<void>;
}

export interface CentralLogin {
  step: LoginStep;
  email: string;
  maskedEmail: string;
  workspaces: CentralWorkspace[];
  selected: CentralWorkspace | null;
  error: TripaulxApiError | null;
  passkeyError: WebAuthnErrorKind | null;
  /** Set while the server refuses this step; cleared once the time is up. */
  lockedUntil?: Date;
  /** Seconds until "send a new code" may be used. */
  resendIn: number;
  mfa: MfaChallenge | null;
  session: WorkspaceSession | null;
  busy: boolean;
  actions: CentralLoginActions;
}

/**
 * State and actions of the central login.
 *
 * `restore` (default true) asks the server once whether a central session
 * survived a reload (cookie mode); the screen then opens on the list.
 */
export function useCentralLogin(options: { restore?: boolean } = {}): CentralLogin {
  const controller = useCentralLoginController();
  const state = useSyncExternalStore(controller.subscribe, controller.getState, controller.getState);
  const resendAt = state.resendAt ? new Date(state.resendAt) : null;
  const resendIn = useCountdown(resendAt);
  const lockLeft = useCountdown(state.lockedUntil ?? null);
  const restore = options.restore !== false;

  useEffect(() => {
    if (restore) void controller.restore();
  }, [controller, restore]);

  const actions = useMemo<CentralLoginActions>(
    () => ({
      submitEmail: controller.submitEmail,
      submitCode: controller.submitCode,
      resendCode: controller.resendCode,
      chooseWorkspace: controller.chooseWorkspace,
      unlockWithPassword: controller.unlockWithPassword,
      acceptInvitation: controller.acceptInvitation,
      unlockWithPasskey: controller.unlockWithPasskey,
      submitMfa: controller.submitMfa,
      back: controller.back,
      reset: controller.reset,
      signOut: controller.signOut,
    }),
    [controller],
  );

  return {
    step: state.step,
    email: state.email,
    maskedEmail: state.maskedEmail,
    workspaces: state.workspaces,
    selected: state.selected,
    error: state.error,
    passkeyError: state.passkeyError,
    lockedUntil: lockLeft > 0 ? state.lockedUntil : undefined,
    resendIn,
    mfa: state.mfa,
    session: state.session,
    busy: state.busy,
    actions,
  };
}
