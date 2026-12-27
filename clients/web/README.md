# @tripaulx/sdk-web

Headless web kit for backends built on **tripaulx-sdk**: the browser side of
the central login, the workspace sessions and passkeys, plus React 19 hooks.
No UI, no runtime dependencies (React is an optional peer).

- Server-side rules and settings: [docs/frontend.md](../../docs/frontend.md).
- The API it talks to: [central](../../docs/central.md) and
  [accounts](../../docs/accounts.md).

## Vendoring

The kit is plain TypeScript source, consumed as a vendored copy (it is not
published to npm). Copy `src/` into the app (e.g. `vendor/sdk-web/src`) and
alias the package name:

```ts
// vite.config.ts
resolve: { alias: { "@tripaulx/sdk-web": path.resolve(__dirname, "vendor/sdk-web/src") } }
```

```json
// tsconfig.json, compilerOptions
"paths": {
  "@tripaulx/sdk-web": ["./vendor/sdk-web/src/index.ts"],
  "@tripaulx/sdk-web/*": ["./vendor/sdk-web/src/*"]
}
```

`@tripaulx/sdk-web` exports everything; `@tripaulx/sdk-web/core` has no React.

## The flow

```
email ──start──▶ code ──code──▶ workspaces ──choose──▶ unlock ──password│passkey──┐
  ▲               │ (trusted browser skips the code)       │ (already unlocked)   │
  └──back─────────┘                                        ▼                      ▼
                                                        entering ◀────────────────┘
                                                           │ redeem the entry pass
                                                  mfa ◀────┤ (authenticator app)
                                                   └──────▶ done
```

1. `start(email)` e-mails a code (or, for a trusted browser, opens the session).
2. `code(ticket, code)` proves the e-mail and lists the workspaces.
3. A workspace that is not `unlocked` asks for its password, or a passkey of
   the account in it.
4. `enter(workspace)` mints a single-use pass; the workspace redeems it and
   issues its own tokens (or asks for the authenticator code).
5. Switching is steps 3 to 4 for another workspace.

## Security model

- **Access token: memory only.** Never `localStorage`/`sessionStorage`, never
  in a URL, never logged. A reload restores it from the refresh cookie.
- **Refresh token: HttpOnly cookie only** (server `REFRESH_COOKIE`, path
  `/w/<id>/` in path mode). A refresh token in a body is ignored.
- **Central session: HttpOnly cookie** (server `CENTRAL_SESSION_COOKIE`).
  Without it, the token of the body is kept in memory and sent in the
  `X-Central-Session` header; a reload then starts over at the e-mail.
- **One workspace at a time.** When a workspace signs in, the previous one is
  logged out on the server (its refresh token revoked) and forgotten here.
- **Single-flight refresh.** Requests that fail with 401 together share one
  refresh; a refused refresh signs the session out (`signed-out` event). A
  session that was logged out or dropped never refreshes by itself again
  (only `redeem`, `verifyMfa` or `restore` bring it back), so a late 401
  cannot revive it and log out the workspace the user switched to.
- **Tokens stay home.** A session only sends its token to an address inside
  its own base URL (`../` and `%2e%2e` are resolved before the check, and a
  path with an encoded `/` or `\` (`%2f`, `%5c`) is refused), and an entry
  pass only goes to its workspace's `enter_url`.
- **Sign-out** logs out every workspace this browser may hold a refresh
  cookie for (the active one and those unlocked in the central list, also
  after a reload), then ends the central session (`forget`).
- **`done` follows its session.** When the session reached at `done` signs
  out (refresh refused, logout), the login goes back to `workspaces`, so a
  login page that redirects on `done` cannot loop.
- **Trusted browser.** With `CENTRAL_SESSION_COOKIE` on, the server keeps the
  device token (skips the e-mail code, never the password) in its own
  HttpOnly cookie and the page never sees it. Without it, the token is kept in
  memory by default. Do not pass a `deviceTokens` store backed by
  `localStorage`: page scripts could copy the token out.

## API

### Core (`@tripaulx/sdk-web/core`)

```ts
createTripaulxClient({ baseUrl?, pathPrefix? = "w", workspaceUrl?, deviceTokens?, fetch? }): TripaulxClient
  .central: CentralApi
  .workspace(id, { url? }): WorkspaceSession   // url from the central list outside path mode
  .active(): WorkspaceSession | null
  .config(): Promise<AuthConfig>
  .deviceTokens: DeviceTokenStore
  .platform: PlatformApi                      // platform staff, public schema

CentralApi
  start(email, { deviceToken? }) -> { kind: "code", ticket, expiresIn, resendIn } | { kind: "session", expiresIn, workspaces }
  code(ticket, code, { trustDevice? }) -> { expiresIn, workspaces, deviceToken?, deviceTokenMaxAge? }
  workspaces() -> CentralWorkspace[]          // { id, name, url, unlocked, passkey, role? }
  password(workspaceId, password) -> CentralWorkspace[]
  passkeyOptions(workspaceId) -> { options, expiresIn }
  passkeyVerify(workspaceId, credentialJSON) -> CentralWorkspace[]
  enter(workspaceId) -> { entryPass, enterUrl, expiresIn }
  forget(); forgetDevice(token); hasSession()

WorkspaceSession
  login(email, password, { deviceToken? }) -> same answer as redeem   // a password login on this schema
  redeem(enterUrl, entryPass) -> { status: "ok", user, staffActor? } | { status: "mfa_required", ticket, mfaMethod, maskedEmail? }
  verifyMfa(ticket, code, { trustDevice?, deviceLabel? }) -> { status: "ok", user, recoveryCodeUsed?, deviceToken? }
  refresh() -> boolean; restore() -> boolean; logout(); drop(); me() -> WorkspaceUser
  fetch(path, init) -> Response; json<T>(path, init) -> T
  onChange(listener) -> unsubscribe            // "signed-in" | "signed-out" | "refreshed" | "user"
  getSnapshot() -> { status: "checking" | "signed-in" | "signed-out", user }

PlatformApi                     // createPlatformApi(publicSession(baseUrl, prefix, { fetch }))
  .session: WorkspaceSession   // the public schema: login -> verifyMfa, restore, logout
  .partners.list() -> PlatformPartner[]       // { id, name, url, active, createdAt, clients, owners: [{ email, accepted }] }
  .partners.create({ name, ownerEmail, ownerName, slug? }) -> PlatformPartner & { ownerInvited: true }
  .partners.setActive(id, active) -> PlatformPartner
  .partners.resendInvitation(id) -> { email, expiresAt, ownerInvited: true }

TripaulxApiError { status, code?, detail?, retryAfter?, fields?, body?, isLockout }

CentralLoginController          // the state machine the React hooks use
```

WebAuthn: `passkeySupported()`, `platformPasskeyAvailable()`,
`toRequestOptions(json)`, `credentialToJSON(credential)`,
`getAssertion(optionsJSON, signal?)` (calls `navigator.credentials.get`
before returning, inside the click), `webauthnErrorKind(error)` →
`"cancelled" | "not_allowed" | "unsupported" | "security" | "timeout" | "unknown"`,
`createPasskeyPrefetch(load)` (fetch the options before the click, for
Safari), `bytesToBase64Url`, `base64UrlToBytes`.

### Platform staff

Staff (active `is_staff` users of the public schema) sign in on the public
schema with the regular login, not through the central login, and then call
the [partner API](../../docs/partners.md#creating-partners-platform-staff):

```ts
const { session, partners } = client.platform;
const answer = await session.login(email, password);          // usually { status: "mfa_required", ticket, ... }
if (answer.status === "mfa_required") await session.verifyMfa(answer.ticket, code);
await partners.create({ name: "Acme Accounting", ownerEmail: "ana@example.com", ownerName: "Ana Souza" });
```

- Same rules as a workspace session: the access token in memory, the refresh
  token in the public schema's HttpOnly cookie (`tpsdk_refresh_public`, its
  own name, so it never shadows a workspace's cookie in path mode; the kit
  never reads it), single-flight refresh.
- It is not a workspace: signing in here does not sign the active workspace
  out, and its token is never sent under `/<prefix>/` (the path-routed
  workspaces), even on the same host (`foreign_url`).
- Branch on the codes: `slug_taken`, `invalid_slug`, `reserved_slug`,
  `invalid_email`, `owner_joined`, `invitation_not_found`, `not_found`.
  Creating takes a few seconds: the schema is built in the request.

### React (`@tripaulx/sdk-web`)

```tsx
<TripaulxProvider client={client} loginOptions={{ autoChooseSingle? }}>

useCentralLogin({ restore? = true }) -> {
  step: "email" | "code" | "workspaces" | "unlock" | "invitation" | "entering" | "mfa" | "done",
  email, maskedEmail, workspaces, selected, error, passkeyError, lockedUntil?, resendIn, mfa, session, busy,
  actions: { submitEmail, submitCode, resendCode, chooseWorkspace, unlockWithPassword,
             unlockWithPasskey, acceptInvitation, submitMfa, back, reset, signOut },
}
useWorkspaceSession(workspaceId, { url? }) -> { status: "checking" | "signed-in" | "signed-out", me, session }
useSwitchWorkspace() -> { switchTo(workspaceId): Promise<{ needsUnlock }>, switching }
useCountdown(secondsOrDate) -> seconds left
useNotifications(session, { enabled? = true, interval? = 60000, onNew? }) -> {
  unread, items, hasMore, loading, error,
  load, loadMore, markRead(ids?), refresh, api: { list, unread, markRead, preferences, setPreference },
}
```

`unlockWithPasskey` must be called straight from the click handler: the
options were prefetched when the unlock step opened, and the ceremony starts
before the first `await`.

`useNotifications` is the bell ([notifications](../../docs/notifications.md)):
call it once, in the signed-in layout. `unread` is null until the first answer
and `items` until `load()`. `session` only needs a `json(path, init)` method,
so an app with its own HTTP client can use it too. Without React:
`new NotificationCenter(createNotificationsApi(session))`.

**Informative invitations** (`config().invitationMode === "informative"`): an
entry of the list with `invitation` (`{ expiresAt, fullName }`; `role` is the
invited one) has no account yet. Choosing it moves to the `invitation` step:
ask the full name (prefill `invitation.fullName`), a new password twice and
the fields of `config().invitationFields`, then call
`acceptInvitation({ fullName, password, passwordConfirm, fields })`. The
account is created, the workspace comes back unlocked and the kit enters it.
Refusals: `invitation_invalid` (revoked, expired or accepted meanwhile: go
back to the list), `invalid` / `password_rejected` with `field`, `locked`.
A session a trusted device opened cannot accept (`code_required`): the
controller goes back to the `code` step by itself, asking `start` with
`requireCode` (the device token is not sent), and the person accepts again
after typing the code.
Without the hook: `client.central.acceptInvitation(workspaceId, input)`.

Errors are data, not text: branch on `error.code` (e.g. `invalid_code`,
`invalid_password`, `locked`, `session_expired`, `password_required`) and
show `error.detail`, translated by the server. Passkey failures are kinds in
`passkeyError`; the app words them.

## Develop

```bash
npm ci
npm run check   # tsc --noEmit + vitest run (jsdom)
```

Tests run against the in-memory backend of `tests/fake-server.ts`. Keep it in
step with the SDK views when the API changes.
