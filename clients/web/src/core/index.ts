/** The framework-free part of the kit: no React import anywhere below. */

export { createTripaulxClient } from "./client";
export type { TripaulxClient, TripaulxClientOptions } from "./client";
export { CENTRAL_SESSION_HEADER, createCentralApi } from "./central";
export type { CentralApi } from "./central";
export { WorkspaceSession } from "./workspace";
export { createPlatformApi, publicSession } from "./platform";
export type {
  NewPartner,
  PartnerOwner,
  PlatformApi,
  PlatformPartner,
  PlatformPartnersApi,
  ResentInvitation,
} from "./platform";
export type { SessionEvent, SessionHost, SessionListener, SessionSnapshot, SessionStatus } from "./workspace";
export { TripaulxApiError, networkError, parseApiError, parseRetryAfter } from "./errors";
export type { TripaulxApiErrorInit } from "./errors";
export { memoryDeviceTokenStore } from "./device-store";
export type { DeviceTokenStore } from "./device-store";
export { CentralLoginController } from "./login";
export type { CentralLoginOptions } from "./login";
export { INITIAL_STATE, maskEmail } from "./login-state";
export type { LoginState, LoginStep } from "./login-state";
export {
  PASSKEY_OPTIONS_MAX_AGE_MS,
  PasskeyError,
  base64UrlToBytes,
  bytesToBase64Url,
  createPasskeyPrefetch,
  credentialToJSON,
  getAssertion,
  passkeySupported,
  platformPasskeyAvailable,
  toRequestOptions,
  webauthnErrorKind,
} from "./webauthn";
export type { PasskeyPrefetch, WebAuthnErrorKind } from "./webauthn";
export type { FetchLike } from "./http";
export type {
  AuthConfig,
  CentralInvitation,
  CentralWorkspace,
  CodeResult,
  EntryPass,
  InvitationAcceptInput,
  MfaChallenge,
  PasskeyOptionsResult,
  RedeemResult,
  RequestOptionsJSON,
  StartCode,
  StartResult,
  StartSession,
  VerifyMfaResult,
  WorkspaceUser,
} from "./types";
export { createNotificationsApi } from "./notifications";
export type {
  AppNotification,
  ListOptions,
  NotificationPage,
  NotificationPreferences,
  NotificationTone,
  NotificationsApi,
} from "./notifications";
export { NotificationCenter } from "./notification-center";
export type { NotificationCenterOptions, NotificationState } from "./notification-center";
