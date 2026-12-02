/** Shapes of the backend answers, in camelCase. */

/** A workspace of the central list (`GET /api/central/workspaces/`). */
export interface CentralWorkspace {
  /** Public id (a UUID); the path segment in path mode. */
  id: string;
  name: string;
  /** Base URL of the workspace, no trailing slash. */
  url: string;
  /** Whether the central session may enter without a password now. */
  unlocked: boolean;
  /** Whether it can be unlocked with a passkey from this page. */
  passkey: boolean;
  /** Role of the account there (`owner`, `admin`, `member`), when the server says. */
  role?: string;
}

/** Answer of `start` when a code was e-mailed. */
export interface StartCode {
  kind: "code";
  ticket: string;
  expiresIn: number;
  /** Seconds until another code may be asked. */
  resendIn: number;
}

/** Answer of `start` for a trusted browser: the session is already open. */
export interface StartSession {
  kind: "session";
  expiresIn: number;
  workspaces: CentralWorkspace[];
}

export type StartResult = StartCode | StartSession;

/** Answer of the code step. */
export interface CodeResult {
  expiresIn: number;
  workspaces: CentralWorkspace[];
  /** Only with `trustDevice`: skips the code on this browser next time. */
  deviceToken?: string;
  deviceTokenMaxAge?: number;
}

/** WebAuthn request options as JSON (base64url strings), straight from the server. */
export type RequestOptionsJSON = Record<string, unknown>;

export interface PasskeyOptionsResult {
  options: RequestOptionsJSON;
  /** Seconds the server keeps the challenge. */
  expiresIn: number;
}

/** The single-use pass of a workspace and where to take it. */
export interface EntryPass {
  entryPass: string;
  enterUrl: string;
  expiresIn: number;
}

/** The account inside a workspace (`/api/auth/me/`). */
export interface WorkspaceUser {
  id: string;
  email: string;
  first_name?: string;
  last_name?: string;
  role?: string;
  is_workspace_admin?: boolean;
  email_verified?: boolean;
  password_login_disabled?: boolean;
  is_staff?: boolean;
  mfa_setup_required?: boolean;
  [field: string]: unknown;
}

/** The second factor a workspace still asks for after the pass. */
export interface MfaChallenge {
  ticket: string;
  mfaMethod: "totp" | "email" | string;
  maskedEmail?: string;
}

export type RedeemResult =
  | { status: "ok"; user: WorkspaceUser; staffActor?: string }
  | ({ status: "mfa_required" } & MfaChallenge);

export interface VerifyMfaResult {
  status: "ok";
  user: WorkspaceUser;
  recoveryCodeUsed?: boolean;
  /** The workspace's own trusted-device token, when `trustDevice` was asked. */
  deviceToken?: string;
}

/** `GET /api/auth/config/`: what the screens need before rendering. */
export interface AuthConfig {
  signupEnabled: boolean;
  registrationEnabled: boolean;
  registrationProfiles: { key: string; required: string[]; optional: string[] }[];
  registrationFields: string[];
  emailVerificationRequired: boolean;
  emailAvailable: boolean;
  mfaPolicy: string;
  baseDomain: string;
  workspaceOriginTemplate: string;
  workspaceRouting: "subdomain" | "path" | "both" | string;
  workspaceUrlTemplate: string;
  /** Absent on servers older than this kit's companion release. */
  centralLoginEnabled?: boolean;
  centralSessionCookie?: boolean;
  refreshCookie?: boolean;
}
