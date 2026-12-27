# Native apps (iOS and Android)

A native app signs in through its own routes, under `/api/native/v1/`. They run
the same flows as the web (login and second factor, e-mail verification,
registration, the central login, sessions), with three differences: **no
cookie** ever goes in or out, **browsers are refused**, and **every request
names the app installation**. Both tokens travel in the JSON body and the app
keeps them in the Keychain or the Keystore.

Portuguese version: [pt-BR/mobile.md](pt-BR/mobile.md). Sessions, refresh
families and revocation are shared with the web: see
[accounts](accounts.md#sessions). The central login: [central](central.md).

## Turning it on

The native API is off by default: every native route answers 404.

```dotenv
APP_NATIVE_API=1               # NATIVE_API_ENABLED
APP_NATIVE_ACCESS_MINUTES=15   # SESSION_NATIVE_ACCESS_SECONDS
APP_NATIVE_REFRESH_DAYS=30     # SESSION_NATIVE_IDLE_SECONDS
APP_NATIVE_SESSION_MAX_DAYS=90 # SESSION_NATIVE_MAX_AGE
APP_IOS_APP_IDS=ABCDE12345.com.example.app        # MOBILE_APPS["ios"]
APP_ANDROID_PACKAGE=com.example.app               # MOBILE_APPS["android"]
APP_ANDROID_CERT_FINGERPRINTS=AB:CD:…:EF          # SHA-256 of the signing certificates
APP_NATIVE_MIN_IOS=                               # NATIVE_MIN_VERSIONS["ios"]
APP_NATIVE_MIN_ANDROID=                           # NATIVE_MIN_VERSIONS["android"]
```

The apps themselves (`MOBILE_APPS`) are only needed for passkeys and
universal links: see [associated domains](#associated-domains-and-passkeys).

Turn it on only with a **shared cache** (Redis, `REDIS_URL`): signing a device
out kills its access token in every process at once only when they share the
cache (`check --deploy` warns otherwise, `tripaulx.W002`).

The template mounts the routes (new projects; see the CHANGELOG to add them to
an existing one):

```python
# config/urls.py (workspaces)
urlpatterns += [
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path("api/native/v1/auth/", include("tripaulx.central.api.urls_native_workspace")),
]

# config/urls_public.py (public hosts)
urlpatterns += [
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path("api/native/v1/central/", include("tripaulx.central.api.urls_native")),
]
```

Native apps need **no CORS**: the template's `CORS_URLS_REGEX` leaves
`/api/native/` out, so a browser never gets an `Access-Control-Allow-Origin`
for them.

## Why separate routes

The web routes put the refresh token and the central session in `HttpOnly`
cookies (`APP_REFRESH_COOKIE`, `APP_CENTRAL_SESSION_COOKIE`) and accept a
request without `Origin`. A mode header on the same routes would let a script
in a page switch the mode and read the tokens. Separate routes make the
behaviour a property of the route: a native route never reads or writes a
cookie, whatever the flags say, and a browser cannot call it.

Hybrid apps (WebViews, Capacitor, Ionic) send `Origin`: they are browsers and
use the web routes and the web kit.

## Headers

| Header | Required | Use |
|---|---|---|
| `X-Installation-Id` | yes | a UUID the app generates on its first run and keeps in the Keychain/Keystore with the tokens. Missing, malformed or the nil UUID: 400 `installation_id_required` |
| `X-Client-Platform` | no | `ios` or `android` (anything else records `unknown`) |
| `X-Client-Version` | no | the app version, up to 40 characters, shown in the session list |
| `X-Device-Name` | no | percent-encoded UTF-8, up to 120 characters: the label of the session ("Jane's iPhone") and of a trusted device |
| `X-Central-Session` | central steps 3 to 5 | the central session; on native routes the only place it is read |
| `Authorization: Bearer <access>` | where a user is needed | `password/change/`, `sessions/...`; optional on `logout/` |
| `Accept-Language` | no | translates `detail` (`en`, `pt-br`) |
| `X-Device-Key` | no | on sign-in: binds the session to a device key ([device keys](#device-keys)) |
| `X-Device-Proof` | on refresh of a bound session | the device's signature ([device keys](#device-keys)) |
| `X-Attestation` | with `ATTESTATION_MODE` on | on sign-in: the app's evidence ([attestation](#app-attestation)) |

Every native route refuses, before anything else:

| Check | Answer |
|---|---|
| `NATIVE_API_ENABLED` off | 404 `not_found` |
| an `Origin` header (any value, `null` too) or any `Sec-Fetch-*` header | 403 `browser_not_allowed` |
| no valid `X-Installation-Id` | 400 `installation_id_required` |
| an app older than `NATIVE_MIN_VERSIONS` for its platform | 426 `client_update_required` (see [minimum version](#minimum-app-version)) |

Browsers send `Origin` and `Sec-Fetch-*` on their own and no script can remove
them; `URLSession`, OkHttp, Ktor, Dart `http` and React Native `fetch` send
neither. A cookie an HTTP stack sends anyway is ignored.

The installation id is an **identifier, not a secret**. It ties a session to
one installation, so a refresh token copied to another installation fails
loudly (and ends the session); it does not prove the app is genuine (that is
stage 3, below). It is stored only as a blind index, never in clear.

## Routes

Workspace routes live on the workspace's base URL (`url` of a central
workspace, or `workspace_url_template` of `GET /api/auth/config/`):
`<workspace>/api/native/v1/auth/...`. Platform staff use the same `auth/`
routes on the app host. Central routes live on the app host:
`<app host>/api/native/v1/central/...`. See [routing](routing.md#native-apps).

| Method | Path | Body | 2xx |
|---|---|---|---|
| POST | `auth/login/` | `{email, password, device_token?}` | `MfaChallenge`, or `NativeSession` (trusted device, no second factor due) |
| POST | `auth/login/verify/` | `{ticket, code, trust_device?, device_label?}` | `NativeSession` (+ `device_token`, `device_token_max_age`) |
| POST | `auth/login/resend/` | `{ticket}` | `{detail}` |
| POST | `auth/email/verify/` | `{email, code}` | `NativeSession` |
| POST | `auth/email/resend/` | `{email}` | `{detail}` |
| POST | `auth/attest/challenge/` | — | `{challenge, expires_in}` (404 while attestation is off) |
| POST | `auth/attest/key/` | `{challenge, key_id, attestation}` (iOS) | 201 `{key_id}` |
| POST | `auth/register/` | as on the web | 201 `{email, profile, email_verification_required, session}` (`session`: `NativeSession` or `null`) |
| POST | `auth/password/reset/` | `{email}` | `{detail}` (same answer for any address) |
| POST | `auth/password/reset/confirm/` | `{email, code, password, password_confirm}` | `{detail}` |
| POST | `auth/passkey/login/begin/` | `{email?}` | `{ticket, options}` |
| POST | `auth/passkey/login/complete/` | `{ticket, credential}` | `NativeSession` |
| POST | `auth/passkey/register/begin/` | bearer | the creation options |
| POST | `auth/passkey/register/complete/` | bearer + `{credential, name?}` | 201 `{passkeys}` |
| POST | `auth/invitations/accept/` | `{token, password, password_confirm, full_name?}` (link invitations) | 201 `NativeSession` |
| POST | `auth/signup/` (app host) | as on the web | 201 `{workspace_…, session}` (`session`: `NativeSession` or `null`) |
| POST | `auth/password/change/` | bearer + `{current_password, new_password, new_password_confirm}` | `{detail}` + the session's next tokens |
| POST | `auth/token/refresh/` | `{refresh}` | `NativeTokens` |
| POST | `auth/logout/` | `{refresh?, everywhere?}`, bearer optional | 204 |
| GET | `auth/sessions/` | bearer | the sessions of the user, paginated |
| DELETE | `auth/sessions/{id}/` | bearer | 204 ("sign out this device") |
| POST | `auth/sessions/revoke-others/` | bearer | `{revoked, legacy_remaining}` |
| POST | `auth/enter/` | `{entry_pass}` | `NativeSession`, or `MfaChallenge` (authenticator app) |
| POST | `central/start/` | `{email, device_token?, require_code?}` | `{ticket, expires_in, resend_in}`, or the open session (as `central/code/`) |
| POST | `central/code/` | `{ticket, code, trust_device?}` | `{session, expires_in, workspaces}` (+ `device_token`) |
| GET | `central/workspaces/` | `X-Central-Session` | `{workspaces}` |
| POST | `central/password/` | `X-Central-Session`, `{workspace, password}` | `{workspaces}` |
| POST | `central/passkey/options/` | `X-Central-Session`, `{workspace}` | `{options, expires_in}` |
| POST | `central/passkey/verify/` | `X-Central-Session`, `{workspace, credential}` | `{workspaces}` |
| POST | `central/invitations/accept/` | `X-Central-Session`, `{workspace, full_name, password, password_confirm, ...fields}` | `{workspaces}` (informative invitations; 404 in link mode) |
| POST | `central/enter/` | `X-Central-Session`, `{workspace}` | `{entry_pass, enter_url, expires_in}` |
| POST | `central/forget/` | `X-Central-Session` | 204 |
| POST | `central/devices/forget/` | `{device_token}` | 204 |

Everything else (`/api/auth/me/`, `/api/v1/...`, the project's own API) is a
bearer route: the app calls it with its access token, exactly like the web.

Passkeys need the apps in `MOBILE_APPS` (see
[associated domains](#associated-domains-and-passkeys)); without them every
passkey ceremony of an app is refused and `central/workspaces/` says
`passkey: false`. An invitation link (`INVITATION_MODE = "link"`) opens the app
as a universal link: the app reads `token` from the URL and posts it to
`auth/invitations/accept/` on the workspace of that address. An app also
accepts invitations through the central login when the project uses
informative invitations (`INVITATION_MODE = "informative"`, see
[central](central.md#informative-invitations)): an entry of
`central/workspaces/` with `invitation` is accepted at
`central/invitations/accept/` with the name, the new password twice and the
fields of `invitation_fields` (`GET /api/auth/config/`), then entered with
`central/enter/` as usual. No link is opened, so no universal link is needed.
A central session the app opened with its trusted-device token answers 403
`code_required` there: call `central/start/` with `require_code: true` (the
device token is ignored, a code is e-mailed), then `central/code/`, and
accept again.

### Answers

```json
// NativeSession: a completed login, a redeemed pass, a registration session
{
  "access": "eyJ…",
  "refresh": "eyJ…",
  "token_type": "Bearer",
  "access_expires_in": 900,
  "refresh_expires_in": 2592000,
  "session": {"id": "6c0e…", "expires_at": "2027-03-02T12:00:00Z"},
  "user": {"id": 7, "email": "jane@example.com", "…": "…"},
  "device_token": "…",          // with trust_device
  "device_token_max_age": 2592000
}

// NativeTokens: the answer of token/refresh/ (no "user", no extras)
// MfaChallenge: {"mfa_required": true, "ticket": "…", "mfa_method": "totp" | "email", "masked_email": "j***e@example.com"}
```

`*_expires_in` are seconds. Schedule the next refresh from the moment the
answer arrived, on a monotonic clock, a little before `access_expires_in`;
never decode a token or trust the device clock.

## Associated domains and passkeys

`MOBILE_APPS` names the project's apps; from it every host serves the two
files the platforms fetch, as JSON with no redirect (404 without an app of
that platform):

```json
// GET /.well-known/apple-app-site-association
{"applinks": {"details": [{"appIDs": ["ABCDE12345.com.example.app"],
   "components": [{"/": "/accept-invitation"}, {"/": "/w/*/accept-invitation"}]}]},
 "webcredentials": {"apps": ["ABCDE12345.com.example.app"]}}

// GET /.well-known/assetlinks.json
[{"relation": ["delegate_permission/common.handle_all_urls",
               "delegate_permission/common.get_login_creds"],
  "target": {"namespace": "android_app", "package_name": "com.example.app",
             "sha256_cert_fingerprints": ["AB:CD:…:EF"]}}]
```

`MOBILE_LINK_PATHS` lists the paths that open the app (AASA syntax, `*`
matches anything); `GET /api/auth/config/` repeats them in `mobile_link_paths`.
`check` refuses a malformed app id or fingerprint (`tripaulx.E005`).

- **iOS:** add `webcredentials:<rp id>` and `applinks:<host>` to the
  Associated Domains entitlement (`?mode=developer` in development skips
  Apple's CDN). The RP ID is the workspace host, or `WEBAUTHN_RP_ID` when the
  project pins the parent domain: the file must be served there too.
- **Android:** list the **Play App Signing** certificate (and the upload one
  for internal builds); declare the App Links with `autoVerify`. Never carry a
  token in a custom scheme (`myapp://`): any app can register it.

**Passkeys.** The ceremonies are the web ones under `auth/passkey/…` and
`central/passkey/…`; the app passes `options` to `ASAuthorizationController`
(iOS) or Credential Manager (Android) and posts the `credential` JSON back.
A native route accepts only the origins the apps sign: `https://<rp id>`
(iOS) and `android:apk-key-hash:<base64url of the certificate's SHA-256>`
(Android, one per fingerprint). `WEBAUTHN_REQUIRE_UV` (`APP_WEBAUTHN_REQUIRE_UV`)
demands biometrics or the device PIN in every ceremony, web and app.

## Minimum app version

`NATIVE_MIN_VERSIONS` (`{"ios": "2.1", "android": "2.1"}`) names the oldest
version still served per platform. An older `X-Client-Version`, or none at
all, gets 426 `client_update_required` with `min_version` on every native
route, refresh included: show an "update the app" screen that links to the
store. Versions compare by their leading dotted numbers (`2.10` > `2.9`;
`2.4.0 (311)` is `2.4.0`). `GET /api/auth/config/` tells the minimums in
`native_min_versions`, so the app can check before it signs in.

## Device keys

A refresh token copied off the phone (a backup, a debugger, malware) should be
useless. Bind the session to a key that cannot leave the device:

1. On first run, create a P-256 key in the **Secure Enclave** (iOS,
   `kSecAttrTokenIDSecureEnclave`) or the **Android Keystore**
   (`KeyGenParameterSpec`, `PURPOSE_SIGN`, `DIGEST_SHA256`, StrongBox when
   available).
2. On every request that may open a session (`login/`, `login/verify/`,
   `passkey/login/complete/`, `register/`, `email/verify/`, `enter/`,
   `invitations/accept/`, `signup/`) send
   `X-Device-Key: es256:<base64url public key>`: SubjectPublicKeyInfo DER
   (Android `getEncoded()`) or the raw 65-byte point (iOS
   `SecKeyCopyExternalRepresentation`). The session is bound to it
   (`device_bound: true` in the session list).
3. Every `token/refresh/` of that session sends
   `X-Device-Proof: <unix seconds>.<base64url signature>`, the ECDSA-SHA256
   signature (DER) of
   `tpsdk-refresh:<unix seconds>:<lowercase hex SHA-256 of the refresh token>`.
   The time may differ from the server's by `NATIVE_DEVICE_PROOF_SKEW`
   seconds (300).

A refresh without a valid proof answers 401 `device_proof_required` or
`device_proof_invalid` and **changes nothing**: the token stays valid for the
app that holds the key, and `device_proof_failed` is signalled.
`NATIVE_DEVICE_KEY = "required"` (`APP_NATIVE_DEVICE_KEY`) refuses a sign-in
without a key (400 `device_key_required`); the default `"optional"` binds only
when the app sends one. On iOS, with attestation on, the App Attest key can be
the device key: `X-Device-Key: appattest:<key id>`, and the proof carries the
assertion (base64url CBOR) of `generateAssertion(keyId, sha256(message))`
instead of a signature.

## App attestation

Attestation proves that a sign-in comes from **your** app, unmodified, on a
genuine device: App Attest (iOS) and Play Integrity (Android).
`ATTESTATION_MODE` (`APP_ATTESTATION_MODE`) is `off` by default; `report`
checks and records (`attestation` in the session list: `passed`, `failed`,
`missing`) and signals `attestation_failed`, but lets everyone in: run it
first, to see how many genuine users fail (simulators, rooted test phones).
`enforce` refuses: 403 `attestation_required` without evidence, 403
`attestation_failed` with a bad one (a verifier that crashes fails closed).

The check runs where every native session opens, so it covers every sign-in
route. For each one:

1. `POST auth/attest/challenge/` → `{challenge, expires_in}` (single use, this
   installation only, from the same base URL as the sign-in).
2. Send `X-Attestation: <base64url of JSON>` on the step that opens the session:
   - **iOS:** `{"challenge", "key_id", "assertion"}`, the assertion (base64)
     of `generateAssertion(keyId, clientDataHash: sha256(challenge))`;
   - **Android:** `{"challenge", "token"}`, a Play Integrity token requested
     with `requestHash = challenge` (standard request) or `nonce = challenge`
     (classic request).

**iOS keys** are registered once per base URL:
`DCAppAttestService.generateKey()`, a challenge, then
`POST auth/attest/key/` with `{challenge, key_id, attestation}` (base64 of
`attestKey(keyId, clientDataHash: sha256(challenge))`): 201 `{key_id}`. The
SDK checks Apple's chain (root embedded), the nonce, the App ID
(`MOBILE_APPS["ios"]`), the environment (`APP_ATTEST_ENVIRONMENT`:
`production`, or `development` for debug builds) and keeps the key; every
assertion must raise its counter. A key belongs to the installation that
registered it.

**Android** needs `tripaulx-sdk[attest-google]` and a Google Cloud service
account allowed to decode tokens (`PLAY_INTEGRITY_CREDENTIALS`: the JSON or a
path to it). The verdict must name the app of `MOBILE_APPS["android"]`,
signed by one of its certificates, `PLAY_RECOGNIZED`, on a device with one of
`PLAY_INTEGRITY_DEVICE_VERDICTS` (`MEETS_DEVICE_INTEGRITY` or
`MEETS_STRONG_INTEGRITY`), for this challenge, issued within
`PLAY_INTEGRITY_MAX_AGE` seconds.

Another vendor (Firebase App Check, ...) plugs in through
`ATTESTATION_VERIFIERS`: `{platform: "dotted.path.Class"}`, a class whose
`verify(evidence, *, client)` returns a `Verdict`. `check` warns
(`tripaulx.W003`) when attestation is on and a platform cannot pass.
`GET /api/auth/config/` tells `attestation_mode` and `native_device_key`.

## Signing in

**In a workspace** (the app knows its address):

1. `POST auth/login/`. A `MfaChallenge` asks for the code: `mfa_method`
   `totp` (authenticator app) or `email` (a code was e-mailed).
2. `POST auth/login/verify/` with the ticket and the code (a recovery code
   works in the same field). `trust_device: true` returns a `device_token`;
   send it in the next `login/` of **this installation** to skip the second
   factor (it is useless anywhere else).
3. Keep `refresh` and `device_token` in the Keychain/Keystore, `access` in
   memory.

**Through the central login** (one e-mail, many workspaces):

1. `POST central/start/` with the e-mail; `POST central/code/` with the
   ticket and the e-mailed code. The answer holds `session`: send it as
   `X-Central-Session` in the next steps.
2. `GET central/workspaces/`; `POST central/password/` unlocks one.
3. `POST central/enter/` mints a single-use pass (60 seconds). Post it to
   `enter_url` (`<workspace>/api/native/v1/auth/enter/`) with the same
   `X-Installation-Id`. The answer is a `NativeSession`, or a `MfaChallenge`
   to finish at `auth/login/verify/` when the account has an authenticator
   app.

A central session, a central trusted device and a pass only work for the
installation that got them: another installation, or the web, gets
`session_expired` or `pass_refused`.

## Refreshing

`POST auth/token/refresh/` with `{refresh}`. Each answer carries a **new**
refresh token: store it before using the access token, and from then on use
only it.

- Retry a failed refresh at once, with backoff, for up to a minute: inside the
  grace window (`SESSION_REUSE_GRACE_SECONDS["native"]`, 60 seconds) the
  previous token gets the current pair again.
- After the window, presenting an older refresh token means someone kept a
  copy: the **whole session is revoked** (401 `session_revoked`) for the app
  and for whoever holds the copy. Sign in again.
- Serialize refreshes in the app (one in flight; the others wait for it).
- A refresh token presented by another installation ends the session too.
- `session_expired` (401): the session was unused for 30 days or reached its
  90 days. Sign in again.

## Signing out

| What | Call | Effect |
|---|---|---|
| Sign out (this app) | `POST auth/logout/` `{refresh}` (bearer optional: works with an expired access token) | ends the session; this installation is no longer trusted to skip the second factor |
| Sign out everywhere | `POST auth/logout/` `{refresh, "everywhere": true}` or with the bearer | ends every session of the account, web included; 401 `not_authenticated` without a valid credential. Only the current refresh token counts (or the previous one inside the grace window): an older one is a reuse and ends only its own session |
| Where you are signed in | `GET auth/sessions/` | paginated `{count, next, previous, results: [{id, client_kind, device_name, app_version, user_agent, ip_hint, method, created_at, last_seen_at, expires_at, current}]}` |
| Sign out another device | `DELETE auth/sessions/{id}/` | ends it (its access token dies at once); a native one also loses its trusted device |
| Sign out the others | `POST auth/sessions/revoke-others/` | `{revoked: n, legacy_remaining}` (always `false` for an app) |

Leaving always works: an unknown or expired refresh token answers 204. After a
logout, delete the tokens from the device whatever the answer.

The web can sign the app out (and the other way round): every session of the
account is listed on both, and the access token of a revoked session gets 401
`session_revoked` on its next request.

## Errors

Every error answers `{detail, code, ...}`: branch on `code`, show `detail`
(already translated by `Accept-Language`). Validation errors add `fields`
(`{field: [messages]}`); a step that refuses one input adds `field` (the name
of the input to fix, e.g. `password` with `password_rejected`); 429 adds
`retry_after` and `Retry-After`.

| Code | Status | What the app does |
|---|---|---|
| `installation_id_required` | 400 | a bug: send `X-Installation-Id` |
| `parse_error` | 400 | a bug: the body is not valid JSON |
| `invalid` | 400 | show `fields` |
| `ticket_expired`, `invalid_code`, `totp_failed`, `password_rejected` | 400 | ask again |
| `invalid_credentials` | 401 | wrong e-mail or password |
| `not_authenticated`, `token_not_valid`, `authentication_failed` | 401 | refresh, or sign in again |
| `session_revoked` | 401 | the session ended (signed out elsewhere, password changed, reuse detected): delete the tokens, sign in |
| `session_expired` | 401 | sign in again (or prove the e-mail again, on the central steps) |
| `pass_refused`, `invalid_password` | 401 | start the central entry again / wrong password |
| `browser_not_allowed` | 403 | a bug: a browser stack called a native route |
| `permission_denied` | 403 | not allowed here (e.g. `register/` while registration is off) |
| `passkey_required`, `email_verification_required`, `login_forbidden`, `password_required` | 403 | the account's rules (see [accounts](accounts.md#errors)) |
| `not_found` | 404 | the native API is off, or the object is gone |
| `client_update_required` | 426 | the app is older than `min_version`: ask the person to update it |
| `device_key_required`, `device_key_invalid` | 400 | send a valid `X-Device-Key` |
| `device_proof_required`, `device_proof_invalid` | 401 | sign the refresh with the device key; if the key is gone, sign in again |
| `attestation_required`, `attestation_failed` | 403 | get a new challenge and attest; still failing: the device or the build is not trusted |
| `throttled`, `locked`, `too_many_codes`, `code_locked` | 429 | wait `retry_after` seconds |
| `method_not_allowed`, `unsupported_media_type` | 405, 415 | a bug: wrong method, or a body that is not `application/json` |

Native routes also count requests per installation (`native_installation`,
60/min). Refresh has its own loose IP bucket (`native_refresh`, 600/min:
phones behind one carrier NAT share an address); the credential checks share
the web's IP buckets, so switching channel buys no extra attempts.

## Storing tokens on the device

- **iOS:** Keychain, `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly` (no
  backup, no migration to another device). Optionally protect the refresh
  token with biometrics (`SecAccessControl`).
- **Android:** Android Keystore (StrongBox when available) wrapping the stored
  tokens (Tink, or `EncryptedSharedPreferences`); exclude the file from backups
  (`android:allowBackup`/`dataExtractionRules`).
- The access token lives in memory only. The installation id lives with the
  refresh token; a reinstall makes a new one (and the old sessions simply
  expire).
- Never log a token, a ticket, a pass, a central session or a device token.
- Certificate pinning is the app's choice. If you pin, pin the SPKI of the
  intermediate or root (for Let's Encrypt, ISRG Root X1/X2) with a backup pin
  and an expiry date (`NSPinnedDomains` on iOS, `network_security_config` with
  `<pin-set expiration>` on Android), never the leaf: it changes key on
  renewal. The server needs nothing.
- Root or jailbreak flags sent by the app are not trusted by the server; app
  attestation (stage 3) is the verifiable signal.

## Pagination

Lists come in three shapes; check each endpoint in the OpenAPI schema:

- paginated, `{count, next, previous, results}` (`sessions/`, most lists):
  `next` is an absolute URL that already carries `/w/<id>/` in path routing;
- an array (some AI lists);
- an object holding an array (`{workspaces: [...]}`, `{rules: [...]}`).

## OpenAPI for code generation

One schema holds every native route:

```bash
DJANGO_SETTINGS_MODULE=config.settings.local uv run python manage.py spectacular \
  --urlconf tripaulx.accounts.api.native.schema_urls \
  --file native.yml --validate --fail-on-warn
```

Each operation's tag tells its base URL: `native-auth` (the workspace; the app
host for platform staff) and `native-central` (the app host). The headers are
documented as parameters (`X-Installation-Id` required) and every operation
lists its error codes.

Inside `v1` changes are additive only: new routes, new optional fields in
answers, new values of an enum (`ClientKindEnum`, `MfaMethodEnum`,
`WorkspaceRoleEnum`, ...) and new error `code`s; never a removed field, a field
that becomes required in a request, or a changed meaning. So a client must:

- ignore keys it does not know;
- decode an unknown enum value without failing (generate enums with an
  `unknown` fallback, e.g. `@unknown default` in Swift, a default case in
  Kotlin's serializer);
- treat an unknown error `code` by its HTTP status.

A breaking change ships as `/api/native/v2/`, served next to `v1`; `v1` keeps
answering for a deprecation period announced in the changelog (at least one
minor release of the SDK).

## Push messages

Register the push token of the session at
`PUT /api/native/v1/notifications/device/`; signing out drops it. See
[notifications](notifications.md#push-messages).

## What comes next

- Android hardware key attestation for device keys (today an `es256` key is
  trusted as the app sends it), and platform staff entry from
  the apps.
