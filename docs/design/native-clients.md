# Design: native clients (iOS/Android) and session families

Portuguese version: [../pt-BR/design/native-clients.md](../pt-BR/design/native-clients.md).

Status: stages A, B and C implemented (unreleased, see "As implemented" in
§14). Scope: `tripaulx-sdk` (`sdk/src/tripaulx`), the
template and the web kit (`clients/web`, only where an error shape changes). Goal:
native iOS/Android apps use the API securely with tokens kept in the Keychain or
the Keystore, and web and native sessions share one model with reuse detection
and immediate revocation. App attestation (stage 3) and associated domains,
native WebAuthn origins and universal links (stage 2) are **not** in this design,
except the opaque passkey user handle.

File references are to the code as released in 0.10.0. Already fixed in 0.10.0
and not repeated here: `NUM_PROXIES` defaults to 1 and `client_ip` follows it
(`settings/rest.py:90`, `vault/pii/network.py`).

## 1. Decisions

| # | Decision |
|---|---|
| D1 | Native clients get **their own routes** under `/api/native/v1/`. Each one never reads or writes a cookie, refuses any request with `Origin` or a `Sec-Fetch-*` header (403 `browser_not_allowed`), requires `X-Installation-Id` and returns tokens in the JSON body. Web routes keep their behaviour; there is no mode header on them. The property "no cookie in, no cookie out" is static per route and tested by a loop over the native URLconf. |
| D2 | **One session model**, `AuthSession`, for web and native, in the `accounts` app: one table per schema (workspaces and the public schema, where platform staff sign in). A session is a refresh-token family. |
| D3 | Reuse detection by a **generation counter** (`gen` claim), not by stored `jti`s. The current generation rotates; the previous generation, inside a short grace window, gets the *current* generation re-issued (no fork); anything else revokes the family. |
| D4 | Every access token carries `sid`. `TenantJWTAuthentication` refuses an access token whose session is revoked or expired, through a cached session state with a database fallback. This is the "equivalent" of SimpleJWT's `CHECK_REVOKE_TOKEN`, which stays **off**: see §4.4. |
| D5 | Lifetimes per client kind: native access 15 min, refresh idle 30 days, absolute 90 days. Web keeps 30 min / 12 h and gains an absolute maximum of **30 days** (configurable). |
| D6 | `client_kind` is one field: `web`, `ios`, `android`, `unknown`. The **route** decides the channel (a web route always records `web`); on native routes `X-Client-Platform` picks `ios`/`android`, anything else is `unknown`. Channel = `web` if `client_kind == "web"`, else `native`. |
| D7 | The installation id is stored only as a **blind index** (`tripaulx.vault.pii.index`, purpose `installation`): workspace scope in workspace tables, platform scope in central tables. Never in clear, never encrypted (nobody needs to read it back). |
| D8 | Access tokens are **channel-agnostic** on bearer routes: a native app calls `/api/auth/me/`, `/api/v1/ai/...` and every other bearer API with its access token. Only the routes that issue, renew or end sessions (and the central login) are channel-bound. |
| D9 | The passkey user handle becomes a random 32-byte value per account, kept in a new SDK model `PasskeyHandle` (SDK migration only: no change to the project's user model). Old passkeys keep working; an assertion's `userHandle`, when present, must be the new handle or the legacy `str(pk)`. |
| D10 | An entry pass minted by a web route in browser cookie mode is bound to an `HttpOnly` nonce cookie; a native pass is bound to `client_kind` and the installation. Redemption refuses a pass whose binding does not match. |
| D11 | One SDK `EXCEPTION_HANDLER` (default in `rest_framework()`) gives **every** error a stable `code`, additively: existing keys stay. |
| D12 | OpenAPI: explicit request **and** response serializers on every auth and central endpoint, one error envelope component, anonymous auth views without authentication classes, and `spectacular --validate --fail-on-warn` in the SDK tests for both URLconfs and for a native-only URLconf. |
| D13 | **No mass logout** on upgrade: tokens without `sid` are accepted until they expire (access) or adopted into a new family on their first refresh (refresh), while `SESSION_LEGACY_TOKENS` is on (default in this release). |
| D14 | The native API is off by default (`NATIVE_API_ENABLED`): every native route answers 404 until a project turns it on. |
| D15 | Out of scope, recorded: native passkey routes and central passkey unlock (stage 2: origins, AASA/assetlinks), invitation accept and signup on native routes (stage 2: universal links), attestation and proof of possession (stage 3), push tokens (to live on `AuthSession` later), native kits. |
| D16 | Three implementation stages (§14), each leaving the suite green: A (web fixes), B (session families, web), C (native routes). No release in between is required; everything goes under `[Unreleased]`. |

## 2. Models

### 2.1 `AuthSession` (`tpsdk_accounts`, every schema)

Inherits `tripaulx.core.models.BaseModel` (UUID pk = `sid`, audit, soft delete;
soft delete unused).

| Field | Type | Personal data | Notes |
|---|---|---|---|
| `id` | UUID | no | the `sid` claim |
| `user` | FK `AUTH_USER_MODEL`, CASCADE, `related_name="auth_sessions"` | no | |
| `client_kind` | `CharField(16)`, choices `web/ios/android/unknown`, `default="web"` (a new table: no database default needed) | no | D6 |
| `method` | `CharField(32)`, blank | no | how it started: `password`, `totp`, `email`, `recovery_code`, `trusted_device`, `passkey`, `central`, `central_passkey`, `invitation`, `registration`, `signup`, `email_verify`, `support`, `legacy`, `internal` |
| `installation` | `CharField(64)`, blank, `default=""`, indexed | blind index only | native only (D7) |
| `device_name` | `PersonalTextField(max_length=120)`, blank | encrypted (workspace key) | `X-Device-Name` (native) |
| `app_version` | `CharField(40)`, blank | no | `X-Client-Version` (native) |
| `user_agent` | `PersonalTextField(max_length=255)`, blank | encrypted | refreshed on rotation |
| `created_ip`, `last_ip` | `PersonalIPField` | encrypted | `vault.pii.network.client_ip` |
| `last_seen_at` | `DateTimeField` | no | set on open and on every refresh |
| `generation` | `PositiveIntegerField`, default 1 | no | the `gen` of the current refresh token |
| `rotated_at` | `DateTimeField`, null | no | start of the grace window of `generation - 1` |
| `refresh_expires_at` | `DateTimeField`, null | no | `exp` of the current generation (idle expiry); null for support sessions |
| `expires_at` | `DateTimeField`, indexed | no | absolute maximum age |
| `revoked_at` | `DateTimeField`, null | no | |
| `revoked_reason` | `CharField(32)`, blank | no | `logout`, `logout_everywhere`, `revoked`, `revoked_others`, `password_changed`, `password_reset`, `deactivated`, `reuse`, `cross_channel`, `installation_mismatch`, `inactive`, `admin` |
| `legacy_jti` | `CharField(64)`, blank, indexed | no | `jti` of the pre-upgrade refresh token this family adopted (§9); to be dropped in a later minor, with confirmation |

Indexes: `(user, revoked_at)`, `expires_at`. Ordering `-last_seen_at`.

### 2.2 Changes to existing models

| Model | Change | Stage | Migration |
|---|---|---|---|
| new `PasskeyHandle` (`tpsdk_accounts`) | `user` OneToOne CASCADE (`related_name="passkey_handle"`), `handle` `CharField(64)` unique (base64url of 32 random bytes) | A | `0005_passkey_handle` + `0006_backfill_passkey_handles` |
| `EntryPass` (`tpsdk_central`) | `bind_hash` `CharField(64)`, blank, `db_default=""` (sha256 of the browser nonce) | A | `0007_entry_pass_bind` |
| `AuthSession` (`tpsdk_accounts`) | new table (§2.1, all fields, the native ones included) | B | `0007_auth_session` |
| `TrustedDevice` | `installation` `CharField(64)`, `db_default=""`, indexed | C | `0008_trusted_device_installation` |
| `CentralSession`, `CentralDevice`, `EntryPass` | `client_kind` `CharField(16)` `db_default="web"`; `installation` `CharField(64)` `db_default=""` (platform-scope index) | C | `tpsdk_central 0008_native_clients` |

Every new column has a database default, so the previous release keeps inserting
during a rolling deploy (the 0.10.0 rule). Nothing is dropped or renamed.

### 2.3 Personal data and retention

- `device_name`, `user_agent`, IPs: encrypted, found by nobody (no index).
- Installation id: index only; a reinstall makes a new id, and the old index
  points at nothing. Workspace peppers are kept across key rotations (vault
  rule), so workspace indexes stay valid; central rows use `candidates()` during a
  global pepper rotation and are short-lived anyway.
- New purge rule in `accounts/personal_data.py`: `accounts.auth_sessions` deletes
  sessions revoked or expired more than `SESSION_RETENTION_DAYS` (30) days ago.
- `docs/privacy.md` (+ pt-BR) gains the row.

## 3. Tokens

### 3.1 Claims

| Claim | Refresh | Access | Notes |
|---|---|---|---|
| `token_type`, `exp`, `iat`, `jti` | yes | yes | SimpleJWT |
| `user_id` | yes | yes | SimpleJWT |
| `schema` | yes | yes | unchanged (`services/tokens.py:23`) |
| `sid` | yes | yes | `AuthSession.id` |
| `gen` | yes | yes (copied) | generation; only read on refresh |
| support actor | no | yes (support only) | unchanged (`central/services/support.py`) |

SimpleJWT copies refresh claims into the access token (`RefreshToken.access_token`),
so `sid`/`gen`/`schema` ride along. New tokens are built from
`TenantRefreshToken()` with explicit claims, **not** `for_user`, so no
`OutstandingToken` row is written for them: `AuthSession` is the source of truth.
The blacklist app stays installed for pre-upgrade tokens and `flushexpiredtokens`.

### 3.2 Lifetimes

| | Web | Native |
|---|---|---|
| Access | `SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]` (30 min) | `SESSION_NATIVE_ACCESS_SECONDS` (15 min) |
| Refresh idle (JWT `exp`) | `SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]` (12 h) | `SESSION_NATIVE_IDLE_SECONDS` (30 days) |
| Absolute maximum (`expires_at`) | `SESSION_WEB_MAX_AGE` (30 days) | `SESSION_NATIVE_MAX_AGE` (90 days) |
| Reuse grace | `SESSION_REUSE_GRACE_SECONDS["web"]` (30 s) | `["native"]` (60 s) |
| Support session (staff entry) | access only, `expires_at = now + access` | n/a |

Refresh `exp = min(now + idle, expires_at)`; access `exp = min(now + access, expires_at)`.
The web maximum is new (today a web session renews forever while refreshed within
12 h). 30 days matches `TRUSTED_DEVICE_MAX_AGE` and `CENTRAL_DEVICE_MAX_AGE`: a
browser kept signed in for a month signs in once more. Projects raise or lower it
with `APP_WEB_SESSION_MAX_DAYS`. Sessions adopted at upgrade start their 30 days at
adoption (§9), so nobody is cut at deploy. The refresh cookie's `Max-Age` becomes
`refresh_expires_at - now` (12 h for a fresh login, as today).

### 3.3 Opening a session

`sessions.open_session(user, request, method)` creates the row from the
`ClientInfo` of the request (§5.1) and returns the pair. It replaces
`tokens.tokens_for` inside `login.complete_login`, the password change, the
entry-pass redemption and the support entry. `tokens.tokens_for(user, request=None)`
and `tokens.refresh_for(user)` stay public and open a `web` session with method
`internal` (used by `core/testing/cases.py` and the backlog playground).

### 3.4 Refresh algorithm (web and native)

```
refresh(raw, client):                       # client = ClientInfo of the route
  token = TenantRefreshToken(raw)           # signature, exp, schema claim, blacklist
  if "sid" not in token: return legacy.adopt(token, client)          # §9
  with transaction.atomic():
    s = AuthSession.objects.select_for_update()
          .filter(pk=token["sid"], user_id=token["user_id"]).first()
    now = timezone.now()
    if s is None or s.revoked_at:            raise SessionRevoked
    if now >= s.expires_at:                  raise SessionExpired
    if channel(client) != channel(s):        revoke(s, "cross_channel");        raise SessionRevoked
    if s.installation != client.installation:revoke(s, "installation_mismatch");raise SessionRevoked
    if not user_authentication_rule(s.user): revoke(s, "inactive");             raise SessionRevoked
    if token["gen"] == s.generation:
        s.generation += 1; s.rotated_at = now
        s.refresh_expires_at = min(now + idle(s), s.expires_at)
    elif token["gen"] == s.generation - 1 and now - s.rotated_at <= grace(s):
        pass                                 # re-issue the current generation, same exp
    else:
        revoke(s, "reuse"); refresh_reuse_detected.send(...)
        audit.record("auth.refresh_reuse", schema=..., request=..., sid=s.pk)
        raise SessionRevoked
    s.last_seen_at = now; s.last_ip = client.ip; s.user_agent = client.user_agent
    s.app_version = client.app_version or s.app_version
    s.save(update_fields=[...])
  return pair(s)                             # refresh: gen=s.generation, exp=s.refresh_expires_at
```

- `select_for_update` serializes concurrent refreshes of one family: two requests
  with the current token produce one rotation and one re-issue of the same
  generation, never two live chains (today's race in SimpleJWT's
  `TokenRefreshSerializer.validate`).
- The grace path issues the **current** generation, not a new one, so two tabs (one
  cookie jar) or a retried mobile request converge on one token. A thief holding
  the previous token inside the grace window gets the current one too: bounded by
  the window and, on native, by the installation match.
- A rotation by the **previous release** during a rolling deploy keeps `gen`
  (SimpleJWT copies claims, blacklists the old `jti`), so the new release accepts
  its token as current: no false reuse.
- Errors: `session_revoked` (401) for revoked, reused, cross-channel, wrong
  installation, inactive user; `session_expired` (401) for the absolute maximum or
  an expired JWT; `token_not_valid` (401, SimpleJWT) for a malformed token or another
  workspace's token.

## 4. Revocation

### 4.1 Triggers

| Event | Sessions revoked | Reason | Also |
|---|---|---|---|
| Web `logout/` | the bearer's `sid` and the family of the refresh token given (body or cookie) | `logout` | cookie cleared |
| Web `logout/` `{"everywhere": true}` | all of the user's | `logout_everywhere` | |
| Native `logout/` | the family of the refresh token (any generation) | `logout` | trusted devices of that installation |
| Native `logout/` `{"everywhere": true}` | all; needs a valid current credential | `logout_everywhere` | |
| `DELETE sessions/<id>/` | that one (the caller's own) | `revoked` | native: trusted devices of that installation |
| `POST sessions/revoke-others/` | all but the bearer's | `revoked_others` | |
| Password change | all but the current; the current rotates | `password_changed` | trusted devices (unchanged) |
| Password reset | all | `password_reset` | trusted devices (unchanged) |
| Member deactivated, partner seat removed (`passwords.end_sessions`) | all | `deactivated` | trusted devices (unchanged) |
| Reuse detected | that family | `reuse` | signal + audit |
| Cross-channel or installation mismatch on refresh | that family | `cross_channel` / `installation_mismatch` | |
| Admin action | selected | `admin` | |

`tokens.blacklist_all` becomes a thin wrapper of `sessions.revoke_all` (it also
blacklists outstanding legacy tokens while they exist).

### 4.2 Path

```
revoke(qs, reason):
  ids = list(qs.filter(revoked_at=None).values_list("pk", flat=True))
  qs.filter(pk__in=ids).update(revoked_at=now, revoked_reason=reason)
  on_commit: cache.set_many({state_key(sid): REVOKED for sid in ids},
                            timeout=max access lifetime + 60)
  session_revoked.send(user=..., session_ids=ids, reason=reason)

state(sid):                                   # TenantJWTAuthentication
  value = cache.get(state_key(sid))           # "tpsdk:sid:<schema>:<sid>"
  if value is None:
     row = AuthSession.objects.filter(pk=sid).values("revoked_at", "expires_at")
     value = ACTIVE if row and not revoked and now < expires_at else REVOKED
     cache.set(key, value, timeout=min(SESSION_STATE_CACHE_SECONDS, seconds to expires_at))
  return value
```

- `TenantJWTAuthentication.get_validated_token`: after the schema check, an access
  token with a `sid` whose state is not `ACTIVE` raises `AuthenticationFailed`
  with code `session_revoked`. Without `sid`: accepted while
  `SESSION_LEGACY_TOKENS` is on, else 401 `session_revoked`.
- A cache error falls back to the database (never fails open without a check).
- Effect: immediate when the cache write succeeds; otherwise within
  `SESSION_STATE_CACHE_SECONDS` (60 s). With `LocMemCache` and several processes,
  only the process that revoked knows at once: production needs a shared cache
  (new warning check, §11).

### 4.3 Cost

| Operation | Cost |
|---|---|
| Authenticated request | 1 cache GET; on miss 1 primary-key SELECT, then cached ≤ 60 s. The user SELECT SimpleJWT already does is unchanged |
| Refresh | 1 `SELECT ... FOR UPDATE` + 1 UPDATE + the user SELECT, in one transaction |
| Open session | 1 INSERT |
| Revoke n sessions | 1 SELECT of ids + 1 UPDATE + 1 `set_many` |
| Cache memory | one short key per session seen in the last minute |

### 4.4 Why not `CHECK_REVOKE_TOKEN`

It puts `md5(password hash)` in every JWT (readable by anyone holding the token),
it only covers password changes (not logout, reuse or "sign out this device"), and
turning it on refuses every pre-upgrade access token at deploy. The `sid` check
covers every case, password changes included (they revoke the other sessions).
The SDK does not set it; a project may still turn it on.

## 5. Native API

### 5.1 Headers

| Header | Required | Use |
|---|---|---|
| `X-Installation-Id` | yes | canonical UUID generated by the app on first run and kept in the Keychain/Keystore with the tokens. Missing, malformed or nil: 400 `installation_id_required` |
| `X-Client-Platform` | no | `ios` or `android`; anything else records `unknown` |
| `X-Client-Version` | no | app version, ≤ 40 chars, stored in `app_version` |
| `X-Device-Name` | no | percent-encoded UTF-8, ≤ 120 chars after decoding, control characters dropped; label shown in the session list; default label of a trusted device |
| `X-Central-Session` | on central steps 3–5 | the only source of the central session on native routes (no cookie fallback) |
| `Authorization: Bearer` | on `password/change/`, `sessions/*`, optional on `logout/` | |
| `Accept-Language` | no | translates `detail` (already handled by `LocaleMiddleware`) |

`ClientInfo` (`accounts/services/sessions/client.py`) holds `client_kind`,
`installation` (index), `ip`, `user_agent`, `app_version`, `device_name`. Web views
build it from the request; native views from the headers above. Services read it
through `client_of(request)`, so service signatures do not change.

### 5.2 Browser refusal

`NativeMixin.initial()` runs before authentication, permissions and throttles:

| Check, in order | Answer |
|---|---|
| `NATIVE_API_ENABLED` off | 404 `not_found` |
| `Origin` present (any value, `null` included) | 403 `browser_not_allowed` |
| any of `Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-Dest`, `Sec-Fetch-User` present | 403 `browser_not_allowed` |
| `X-Installation-Id` missing or invalid | 400 `installation_id_required` |

Browsers send `Origin` on every non-GET `fetch` and `Sec-Fetch-*` on every request
(Chrome 76+, Firefox 90+, Safari 16.4+); both are forbidden header names, so no
script removes them. URLSession, OkHttp, Ktor, Dart `http` and React Native `fetch`
send neither. Native routes are outside `CORS_URLS_REGEX`, so a browser never gets
an `Access-Control-Allow-Origin` for them. Cookies sent by an app's HTTP stack are
ignored, not refused. Hybrid apps (Capacitor, Ionic, WebViews) send `Origin`: they
use the web routes and the web kit.

`NativeMixin.finalize_response()` skips `cookies.move_refresh` and drops any
cookie a view tried to set (and logs it: it is a bug). Central services receive the
channel through `client_of(request)`: `sessions._token` reads the header only,
`devices.from_request` reads the body only, `sessions.attach`/`devices.attach` do
nothing.

### 5.3 Installation id handling

- Normalized to lowercase canonical form (a new normalizer `installation` in
  `vault/pii/normalize.py`), then indexed: workspace scope for `AuthSession` and
  `TrustedDevice`, platform scope (`scope="platform"`) for `CentralSession`,
  `CentralDevice` and `EntryPass`.
- Refresh: the family's index must equal the request's; a mismatch revokes the
  family (`installation_mismatch`).
- Trusted device (workspace 2FA skip) and central trusted device: a token is valid
  only when the row's `installation` equals the request's (`""` on web). So a web
  device token is useless on native and the reverse.
- Native central session: usable only from native routes with the same
  installation; web central sessions only from web routes. Mismatch: 401
  `session_expired` (same answer as an unknown session).
- Native pass: redeemable only on the native enter route, with the installation
  that asked for it.
- The id is an identifier, not a secret: it ties tokens to one app install and
  makes copy-paste of tokens between installs fail loudly. Proof of possession is
  stage 3.

### 5.4 Routes

Prefix `/api/native/v1/`. Every route: no cookies; §5.2 checks (404, 403
`browser_not_allowed`, 400 `installation_id_required`); errors as in §8.

Workspace base URL (`<workspace_url>/api/native/v1/…`, tenant URLconf; the `auth/`
routes are also mounted on the public URLconf for staff accounts, except `enter/`):

| Method | Path | Request | 2xx response | Errors (besides the common ones) | Throttles |
|---|---|---|---|---|---|
| POST | `auth/login/` | `{email, password, device_token?}` | 200 `MfaChallenge` or `NativeSession` | 400 `invalid`; 401 `invalid_credentials`; 403 `passkey_required`, `email_verification_required`, `login_forbidden`; 429 `throttled` | `auth_login` (IP) + `native_installation` |
| POST | `auth/login/verify/` | `{ticket, code, trust_device?, device_label?}` | 200 `NativeSession` (+ `device_token`, `device_token_max_age`, `recovery_code_used`, `recovery_codes_remaining`) | 400 `ticket_expired`, `invalid_code`, `totp_failed` | `auth_otp` + `native_installation` |
| POST | `auth/login/resend/` | `{ticket}` | 200 `Detail` | | `auth_otp` + `native_installation` |
| POST | `auth/email/verify/` | `{email, code}` | 200 `NativeSession` | 400 `invalid_code` | `auth_otp` + `native_installation` |
| POST | `auth/email/resend/` | `{email}` | 200 `Detail` | | `auth_otp` + `native_installation` |
| POST | `auth/register/` | as web | 201 `{email, profile, email_verification_required, session: NativeSession \| null}` | 400; 403 `permission_denied` (off) | `auth_register` + `native_installation` |
| POST | `auth/password/change/` | bearer + `{current_password, new_password, new_password_confirm}` | 200 `{detail}` + `NativeSession` (same `sid`, next `gen`) | 400 `password_rejected` | `auth_otp` |
| POST | `auth/token/refresh/` | `{refresh}` | 200 `NativeTokens` | 401 `session_revoked`, `session_expired`, `token_not_valid` | `native_refresh` (IP) + `native_installation` |
| POST | `auth/logout/` | `{refresh?, everywhere?}`, bearer optional | 204 | 401 `not_authenticated` (only `everywhere` without a valid current credential) | `native_refresh` |
| GET | `auth/sessions/` | bearer | 200 paginated `AuthSession` list | 401 | `user` |
| DELETE | `auth/sessions/{id}/` | bearer | 204 | 404 `not_found` | `auth_sessions` |
| POST | `auth/sessions/revoke-others/` | bearer | 200 `{revoked}` | | `auth_sessions` |
| POST | `auth/enter/` | `{entry_pass}` | 200 `NativeSession` or `MfaChallenge` (totp) | 401 `pass_refused` | `central_enter` + `native_installation` |

Public host (`<app host>/api/native/v1/central/…`, public URLconf):

| Method | Path | Request | 2xx response | Errors | Throttles |
|---|---|---|---|---|---|
| POST | `central/start/` | `{email, device_token?}` | 200 `CentralStarted` or `CentralOpened` (+ `trusted_device`) | 400; 429 `too_many_codes` | `central_start` + `native_installation` |
| POST | `central/code/` | `{ticket, code, trust_device?}` | 200 `CentralOpened` (+ `device_token`, `device_token_max_age`) | 400 `invalid_code`; 429 `code_locked` | `central_code` + `native_installation` |
| GET | `central/workspaces/` | `X-Central-Session` | 200 `CentralWorkspaces` | 401 `session_expired` | `central_read` |
| POST | `central/password/` | `X-Central-Session`, `{workspace, password}` | 200 `CentralWorkspaces` | 401 `invalid_password`, `session_expired`; 429 `locked` | `central_password` |
| POST | `central/enter/` | `X-Central-Session`, `{workspace}` | 200 `{entry_pass, enter_url, expires_in}` (`enter_url` = `<workspace_url>` + `CENTRAL_NATIVE_ENTER_PATH`) | 401 `session_expired`; 403 `password_required` | `central_enter` |
| POST | `central/forget/` | `X-Central-Session` | 204 | 401 `session_expired` | `central_read` |
| POST | `central/devices/forget/` | `{device_token}` | 204 | | `central_read` |

The native views are the web view classes with `NativeMixin` first in the MRO
(`native(LoginView)` builds `NativeLoginView`); only refresh and logout have their
own native view (different authentication). Domain logic stays in the services.

### 5.5 Response shapes

```json
// NativeSession (login completed, redemption, registration session, password change)
{ "access": "…", "refresh": "…", "token_type": "Bearer",
  "access_expires_in": 900, "refresh_expires_in": 2592000,
  "session": { "id": "uuid", "expires_at": "2027-03-02T12:00:00Z" },
  "user": { … }, "device_token": "…?", "device_token_max_age": 2592000 }

// NativeTokens (refresh): the same without "user" and the extras
// MfaChallenge: { "mfa_required": true, "ticket": "…", "mfa_method": "totp|email", "masked_email": "…?" }
```

`*_expires_in` are seconds: the app schedules refreshes from the moment it got the
answer (monotonic clock) and never decodes the JWT. Web shapes do not change.

### 5.6 Throttles

Native routes reuse the web scopes for credential checks (one IP budget for both
channels: switching channel buys no extra attempts) and add
`native_installation` (60/min per installation index, a new `InstallationRateThrottle`
in `accounts/api/native/throttling.py`; cache key holds the index, never the id).
Refresh gets its own looser IP scope, `native_refresh` (600/min): thousands of
phones behind one carrier NAT refresh every 15 minutes, and a refresh token is
unguessable. `auth_sessions` (30/min) covers the revoke endpoints on both channels.

### 5.7 Cross-channel rules

| Presented | On | Result |
|---|---|---|
| web refresh token | native refresh | revoke family, 401 `session_revoked` |
| native refresh token | web refresh | revoke family, 401 `session_revoked` |
| access token of either | any bearer route | accepted (D8) |
| web central session | native central route | 401 `session_expired` |
| native central session | web central route | 401 `session_expired` |
| web pass | native `auth/enter/` | 401 `pass_refused` (burned) |
| native pass | web `auth/enter/` | 401 `pass_refused` (burned) |
| native pass, other installation | native `auth/enter/` | 401 `pass_refused` (burned) |
| device token of the other channel or installation | login / central start | ignored (second factor or code asked) |

### 5.8 Session endpoints (web `/api/auth/…` and native `/api/native/v1/auth/…`)

| Method | Path | Answer |
|---|---|---|
| GET | `sessions/` | paginated `[{id, client_kind, device_name, app_version, user_agent, ip_hint, method, created_at, last_seen_at, expires_at, current}]`, active only (not revoked, not expired), newest activity first. `ip_hint` masks the address (`203.0.113.x`, IPv6 `/48`) |
| DELETE | `sessions/{id}/` | revoke one of the caller's sessions ("sign out this device"); the current one is allowed (= logout); someone else's or an inactive one: 404 |
| POST | `sessions/revoke-others/` | `{revoked: n}` |
| POST | `logout/` with `{"everywhere": true}` | sign out everywhere, the current session included |

Admin: `AuthSessionAdmin` (read-only, action "Revoke", exact search by user
e-mail through the index). `/api/auth/config/` gains `native_api_enabled`
(additive).

## 6. Web fixes (stage A)

### 6.1 5a: passkey user handle

- **Confirmed.** `accounts/services/passkeys/ceremonies.py:35`:
  `user_id=str(user.pk).encode()`. Primary keys repeat in every schema; with one RP
  ID for several workspaces (path mode, or `WEBAUTHN_RP_ID` pinned), "user 1" of A
  and of B share `(rpId, userHandle)` and a platform authenticator replaces A's
  passkey when B registers. Same file, lines 45 and 54: the registration
  challenge key `tpsdk:webauthn:reg:<pk>` also collides across schemas in a shared
  cache (one person's "begin" overwrites another's).
- **Approach.** `PasskeyHandle` (§2.2) and `services/passkeys/handles.py`:
  `handle_for(user)` (get or create, retry on `IntegrityError`), `matches(user, raw)`
  (new handle or legacy `str(pk)`, constant-time). Registration uses
  `user_id=handle_for(user)` and the challenge key
  `tpsdk:webauthn:reg:<schema>:<pk>`. `assertions.check_assertion` reads
  `response.userHandle` (base64url) when present and refuses it unless
  `matches(stored.user, …)` (py_webauthn 3.0.1 does not check it). Lookup stays by
  `credential_id`, so existing passkeys keep working.
- **Migration.** `0005_passkey_handle` (table), `0006_backfill_passkey_handles`
  (`RunPython`, `atomic = False`, batches of 500, idempotent: one handle per
  existing user; reverse is a no-op). Users created later get one at their first
  registration.
- Passkeys already lost on a device through the collision cannot be restored:
  people register them again (CHANGELOG note).

### 6.2 5b: invitation link in path mode

- **Confirmed.** `accounts/api/views/invitations.py:44` builds
  `origin=f"{request.scheme}://{request.get_host()}"`. In path mode the host has no
  `/w/<public_id>`, so the link opens the public schema, where the token does not
  exist. Partners already use `workspace_url` (`partners/services/owners.py:60`).
- **Approach.** `origin=workspace_url(request, request.tenant)` (subdomain: same as
  today; path: `<app host>/w/<id>`; both: the workspace's domain or its path).
  `INVITATION_ACCEPT_URL` keeps `{origin}`.
- **Test.** `tests/accounts/test_invitation_link_routing.py`: path mode contains
  `/w/<public_id>/accept-invitation?token=`; subdomain mode unchanged.

### 6.3 5c: entry pass bound to the browser

- **Confirmed.** `central/api/views/workspaces.py:53-57` returns the pass in the
  body; `central/api/views/enter.py:76-80` lets a request without `Origin` redeem
  it. With the central session in an `HttpOnly` cookie, a script injected in the
  central page can still mint a pass and redeem it from another machine, receiving
  a fresh refresh token in `Set-Cookie` (`HttpOnly` protects a stored token, not
  the issuing of a new one).
- **Approach** (`central/services/pass_binding.py`): when a **web** route mints a pass
  (`central/enter/`, `staff/enter/`) and the browser cookie mode is on
  (`CENTRAL_SESSION_COOKIE` or `REFRESH_COOKIE`), reuse the request's
  `CENTRAL_PASS_BIND_COOKIE_NAME` (`tpsdk_pass_bind`) nonce or create one (32
  random bytes), set it `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`,
  `Max-Age=CENTRAL_SESSION_SECONDS`, with `Domain=BASE_DOMAIN` in subdomain and
  `both` modes, host-only in path mode; store `sha256(nonce)` in `bind_hash`. The
  web redemption burns the pass first (rule 1 stays), then refuses with
  `pass_refused` (log reason `unbound`) when `bind_hash` is set and the cookie's hash
  does not match. Once the browser holds the cookie, one nonce serves every later
  pass, parallel ones included; the first passes of a browser must be minted one
  at a time (each would mint its own nonce and the last `Set-Cookie` wins).
- **Limits.** Not bound (and documented): body mode (a script reads the session
  token anyway), and a workspace whose address the cookie cannot reach (a custom
  domain in `both` mode, or a central host outside `BASE_DOMAIN`). Passes in flight
  at deploy have an empty `bind_hash` and redeem as before.
- Web kit: none. `fetch` already sends `credentials: "include"`, and the workspace
  is same-site with the central host in subdomain and path modes.
- `central/checks.py`: the bind cookie name joins the `tripaulx.E001` name clash check.

### 6.4 5d: OpenAPI for login and central

- **Confirmed** with drf-spectacular 0.30.0: the public URLconf warns twice about
  `CodeRequest`/`Code` (`central/api/serializers.py:17` versus
  `accounts/api/serializers/auth.py:50`); `login/`, `login/verify/`,
  `passkey/login/complete/`, `logout/`, `register/`, `enter/`, `central/enter/`
  and others document the request serializer as the response; no 4xx anywhere;
  `X-Central-Session` absent. Plan in §7.

### 6.5 5e: a `code` on every error

- **Confirmed.** No `EXCEPTION_HANDLER` in `settings/rest.py:77-94`;
  `AccountsErrorMixin.handle_exception` (`accounts/api/views/base.py:25-34`) only
  covers `AccountsError`. DRF validation errors are `{field: [..]}` with no code,
  throttles `{detail}`, `NotAuthenticated`/`PermissionDenied`/`NotFound` `{detail}`;
  SimpleJWT already adds `code`.
- **Approach.** `tripaulx/core/api/exceptions.py: exception_handler`, default in
  `rest_framework()` (`EXCEPTION_HANDLER`), so the template gets it through the helper:
  1. `AccountsError` (any SDK view, not only accounts ones): `{detail, code, **extra}` +
     `Retry-After`, through one function shared with the mixin (no duplicated rule).
  2. Else DRF's handler, then normalize: a dict with `detail` and no `code` gets
     `exc.get_codes()` (if a string) or `exc.default_code`
     (`not_authenticated`, `authentication_failed`, `permission_denied`,
     `not_found`, `method_not_allowed`, `parse_error`, `unsupported_media_type`,
     `not_acceptable`); `Throttled` adds `code: "throttled"`, `retry_after`.
  3. `ValidationError`: keeps every field key, adds `code: "invalid"` (the value
     the web kit already derives), `detail` (first message) and `fields`
     (`{field: [messages]}`). A list body becomes
     `{detail, code: "invalid", non_field_errors: [...], fields: {...}}`. A field
     named `code`, `detail` or `fields` appears only inside `fields`.
  4. Any other exception with `DEBUG` off: logged (redacted, as today), 500
     `{detail, code: "server_error"}` after `set_rollback()`. With `DEBUG` on, the
     exception propagates as today.
- Web kit (`clients/web/src/core/errors.ts`, `fieldsOf`): also read `body.fields`, so
  field messages of a field named `code` survive; one test. Nothing else changes in
  the kit (it branches on `session_expired`, `ticket_expired`, `password_required`).
- Behaviour note for projects (CHANGELOG): a 401 without a server code used to be
  read by the kit as `unauthorized`; it now carries `not_authenticated`,
  `token_not_valid` or `session_revoked`.

## 7. OpenAPI plan

| Item | Change |
|---|---|
| Component collision | rename `central.api.serializers.CodeSerializer` to `CentralCodeSerializer` (`CentralCodeRequest`); keep `CodeSerializer` as an alias for imports. `central/api/serializers.py` becomes a package (`input.py`, `output.py`) |
| Response serializers | `accounts/api/serializers/responses.py`: `SessionResponse`, `MfaChallengeResponse`, `LoginResponse` (`PolymorphicProxySerializer`, `oneOf` challenge/session), `TokenPairResponse`, `RegistrationResponse`, `PasswordChangedResponse`, `PasskeyLoginBeginResponse`, `DetailResponse`, `AuthConfigResponse`, `AuthSessionSerializer`; central `output.py`: `CentralStartedResponse`, `CentralOpenedResponse`, `CentralWorkspacesResponse`, `EntryPassResponse`, `EnterResponse` (`oneOf` session/challenge/support). WebAuthn options stay free-form objects, named |
| Errors | `ErrorSerializer` `{detail, code, retry_after?, fields?}` and `accounts/api/openapi.py: errors(*statuses, codes=...)` returning `OpenApiResponse`s whose description lists the codes; every auth and central operation declares its 4xx |
| Status codes | `logout/` 204, `register/` and `invitations/accept/` 201, `central/forget/` and `devices/forget/` 204 |
| Headers | `X-Central-Session` as an `OpenApiParameter` on central steps 3–5; native operations get `X-Installation-Id` (required), `X-Client-Platform`, `X-Client-Version`, `X-Device-Name` through `NativeAutoSchema` on `NativeMixin`, and the tag `native` |
| Anonymous views | `authentication_classes = []` on login, verify, resend, refresh, passkey login, e-mail verify/resend, password reset, invitation accept, register, signup, workspace lookup: the schema drops `jwtAuth` there, and a stale bearer no longer turns these into 401 |
| Drift | output serializers document; views keep building the dicts. A contract helper in the tests checks that real answers of the key endpoints only use declared fields and carry the required ones |
| CI | `tests/test_openapi.py`: `spectacular --validate --fail-on-warn` on `tests.project.urls`, `tests.project.urls_public` and the native-only URLconf; asserts `login/` `oneOf`, `logout/` 204, `register/` 201, the error component, `X-Installation-Id` required on native operations |
| Native artifact | `tripaulx/accounts/api/native/schema_urls.py` mounts every native route (workspace and central) for codegen: `manage.py spectacular --urlconf tripaulx.accounts.api.native.schema_urls --file native.yml --validate --fail-on-warn`. Tags tell which base URL (workspace or public host) serves each operation |

The `untyped` helper stays for the endpoints outside this scope (TOTP, devices,
partners, AI); they produce no warning.

## 8. Error codes

Envelope: `{detail, code, ...}`; validation adds `fields`; 429 adds `retry_after`
and `Retry-After`. Clients branch on `code`, show `detail`.

| Code | Status | When | New |
|---|---|---|---|
| `invalid` | 400 | serializer validation (`fields`), generic service refusal | code added to DRF errors |
| `parse_error`, `unsupported_media_type` | 400, 415 | bad body | code added |
| `installation_id_required` | 400 | native route without a valid `X-Installation-Id` | yes |
| `not_authenticated` | 401 | no bearer where one is required | code added |
| `authentication_failed`, `token_not_valid` | 401 | bad bearer / malformed or foreign token (SimpleJWT) | |
| `session_revoked` | 401 | session revoked, reused, cross-channel, other installation, inactive user; access token of such a session | yes |
| `session_expired` | 401 | absolute maximum reached or refresh JWT expired (accounts); central session ended (existing) | extended |
| `invalid_credentials`, `pass_refused`, `invalid_password`, `passkey_failed` | 401 | existing | |
| `browser_not_allowed` | 403 | native route called by a browser | yes |
| `permission_denied` | 403 | DRF permission refusal | code added |
| `passkey_required`, `email_verification_required`, `login_forbidden`, `password_required`, `forbidden` | 403 | existing | |
| `not_found` | 404 | unknown object, native API off, central on a workspace | code added |
| `method_not_allowed`, `not_acceptable` | 405, 406 | | code added |
| `throttled` | 429 | DRF throttles (`retry_after`) | code added |
| `locked`, `too_many_codes`, `code_locked` | 429 | existing | |
| `server_error` | 500 | unhandled error, `DEBUG` off | yes |
| `ticket_expired`, `invalid_code`, `totp_failed`, `password_rejected`, `passkey_unavailable`, `membership_rejected`, partner codes | 400 | existing | |

## 9. Migrations and upgrade

| Credential in hand at deploy | What happens |
|---|---|
| Access token without `sid` (≤ 30 min left) | accepted until it expires (`SESSION_LEGACY_TOKENS` on) |
| Refresh token without `sid` (≤ 12 h left) | first refresh adopts it: inside a transaction, lock its `OutstandingToken`, create a `web` (or native-route kind) `AuthSession` with `method="legacy"`, `legacy_jti=<jti>`, `rotated_at=now`, `expires_at = now + max age`, blacklist the old `jti`, answer a pair of the new family. A concurrent second adoption of the same token finds the family by `legacy_jti` inside the grace window and gets the current generation; after it, the token is blacklisted (401 as today) |
| Blacklisted legacy token | 401 `token_not_valid`, as today |
| Trusted device, central session, central trusted browser | keep working (`client_kind` defaults to `web`, `installation` to `""`) |
| Entry pass in flight (≤ 60 s) | redeemed; empty `bind_hash`, kind `web` |
| Passkeys | keep working; the next registration of the account uses its random handle |
| Previous release still running (rolling deploy) | its rotations keep `gen` (accepted as current); its new logins issue tokens without `sid` (adopted later) |

So **nobody is logged out by the upgrade**. `SESSION_LEGACY_TOKENS` defaults to
`True` in this release and is meant to become `False` in the next minor (CHANGELOG
says so); after that, a token without `sid` is refused (absence of a claim never
counts as permission, as with `schema`). Dropping `legacy_jti` and the blacklist app
is a later change that needs explicit confirmation.

Migrations: `tpsdk_accounts 0005`–`0008`, `tpsdk_central 0007`–`0008`, all additive,
`migrate_schemas` (shared, then every schema). The backfill of passkey handles is
the only data migration (batched, resumable). Reverse migrations drop the new
tables and columns; a downgraded release ignores the extra claims.

## 10. Settings and environment

| `TRIPAULX` key | Default | Template env | |
|---|---|---|---|
| `NATIVE_API_ENABLED` | `False` | `APP_NATIVE_API` (`0`) | off: native routes 404 |
| `SESSION_WEB_MAX_AGE` | 30 days | `APP_WEB_SESSION_MAX_DAYS` (`30`) | absolute web maximum |
| `SESSION_NATIVE_ACCESS_SECONDS` | 900 | `APP_NATIVE_ACCESS_MINUTES` (`15`) | |
| `SESSION_NATIVE_IDLE_SECONDS` | 30 days | `APP_NATIVE_REFRESH_DAYS` (`30`) | |
| `SESSION_NATIVE_MAX_AGE` | 90 days | `APP_NATIVE_SESSION_MAX_DAYS` (`90`) | |
| `SESSION_REUSE_GRACE_SECONDS` | `{"web": 30, "native": 60}` | — | |
| `SESSION_STATE_CACHE_SECONDS` | 60 | — | access-check cache |
| `SESSION_RETENTION_DAYS` | 30 | — | purge of ended sessions |
| `SESSION_LEGACY_TOKENS` | `True` | — | §9 |
| `CENTRAL_NATIVE_ENTER_PATH` | `/api/native/v1/auth/enter/` | — | |
| `CENTRAL_PASS_BIND_COOKIE_NAME` | `tpsdk_pass_bind` | — | |

`rest_framework()` gains `EXCEPTION_HANDLER` and the rates `native_refresh`
(`600/min`), `native_installation` (`60/min`), `auth_sessions` (`30/min`). Web access
and idle lifetimes stay in `SIMPLE_JWT`. Native API checks (accounts, new
`checks.py`): a warning when `NATIVE_API_ENABLED` is on with a per-process cache
(`LocMemCache`, `DummyCache`), and the template's `prod.py` already uses Redis when
`REDIS_URL` is set.

## 11. Template changes

| File | Change |
|---|---|
| `config/urls.py` | `path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native"))`, `path("api/native/v1/auth/", include("tripaulx.central.api.urls_native_workspace"))` |
| `config/urls_public.py` | `path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native"))`, `path("api/native/v1/central/", include("tripaulx.central.api.urls_native"))` |
| `config/settings/base_parts/rest.py.jinja` | `CORS_URLS_REGEX = r"^/api/(?!native/).*$"` with a comment: native apps need no CORS |
| `config/settings/base_parts/tripaulx.py.jinja` | the keys of §10 read from `APP_*` |
| `.env.example.jinja`, `.env.prod.example.jinja` | `APP_NATIVE_API=0`, `APP_NATIVE_ACCESS_MINUTES=15`, `APP_NATIVE_REFRESH_DAYS=30`, `APP_NATIVE_SESSION_MAX_DAYS=90`, `APP_WEB_SESSION_MAX_DAYS=30` |
| `docs/frontend.md` (+ pt-BR) | pass-binding cookie; "the web kit is for browsers; native apps use `/api/native/v1/`" |
| `CLAUDE.md.jinja` | one rule: native apps keep tokens in the Keychain/Keystore and never call web auth routes |

No `copier.yml` question: the env flag is enough. `Dockerfile`, `entrypoint.sh`
unchanged; `docs/deployment.md.jinja` keeps `flushexpiredtokens` (legacy rows) and
`purge_personal_data` covers sessions.

## 12. Docs plan

- `docs/mobile.md` + `docs/pt-BR/mobile.md` (new): why separate routes; headers;
  sequences (workspace login + 2FA; central start → code → workspaces → password →
  enter → native redemption; refresh with families and the grace window; reuse and
  revocation as seen by the app; logout, sign out this device, everywhere);
  response and error shapes with the code table; storage on the device (iOS
  Keychain `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`, Android Keystore,
  access token in memory only, never log tokens); refresh scheduling from
  `*_expires_in`; localization (`Accept-Language`, branch on `code`); pagination
  formats; certificate pinning advice (pin intermediates, backup pins); what stage
  2 adds (associated domains, native passkeys, universal links for invitations,
  `min_client_versions`) and stage 3 (attestation, key-bound refresh).
- `docs/accounts.md` (+ pt-BR): Sessions (families, lifetimes, reuse, revocation,
  endpoints, signals, admin), Errors (handler, full table), Passkeys (handle),
  Invitations (link from `workspace_url`), Settings, Endpoint summary.
- `docs/central.md` (+ pt-BR): native routes, `client_kind`, pass binding (web cookie,
  native installation), the new codes.
- `docs/privacy.md` (+ pt-BR): `AuthSession` row in the tables, installation index,
  retention.
- `docs/routing.md` (+ pt-BR): native base URLs per routing mode.
- `CHANGELOG.md` `[Unreleased]` with an "Upgrade (projects)" section (§14 lists the
  items per stage).

## 13. Test plan

pytest from `sdk/` against the local PostgreSQL only; one suite at a time.

| Area | Tests (stage) |
|---|---|
| Passkey handle | two workspaces, same pk: different handles; registration uses the handle; old credential (handle = pk) still authenticates; a foreign `userHandle` is refused; challenge keys of two schemas do not collide; backfill idempotent (A) |
| Invitation link | path mode has `/w/<id>/`; subdomain unchanged (A) |
| Pass binding | cookie mode: redemption without the cookie refused and the pass burned; with it accepted; a pass asked after the first shares its nonce; body mode unaffected; custom domain in `both` mode unbound (A) |
| Exception handler | each DRF exception gets its code; validation keeps field keys and adds `fields`; `code` field collision; throttle `retry_after`; 500 envelope with `DEBUG` off; `AccountsError` outside accounts views (A) |
| OpenAPI | `--validate --fail-on-warn` on both URLconfs (A) and the native one (C); shape assertions; response contract helper (A) |
| Families | login opens a session; rotation bumps `gen`; previous gen inside grace re-issues the same gen; after grace revokes, signals, audits; old access refused at once (B) |
| Concurrency | `TransactionTestCase` (public schema), two threads refresh the same token: one rotation, one re-issue, one family alive (B) |
| Lifetimes | idle and absolute maximum; refresh `exp` never past `expires_at`; cookie `Max-Age` (B, native values in C) |
| Revocation | logout, everywhere, sessions DELETE (own only, 404 otherwise), revoke-others, password change (current survives, rotates) and reset, member deactivation, partner seat removal; access dies at once; cache miss falls back to DB; cache error falls back to DB (B) |
| Legacy | sid-less access accepted while on, refused when off; sid-less refresh adopted once; concurrent adoption converges; blacklisted legacy refused; old-release rotation (same `gen`) accepted (B) |
| Existing tests to update | `test_refresh_cookie.py` (rotation, logout), `test_jwt_tenant.py` (logout), `test_password_reset.py`, partner seat tests, `test_rest_settings.py` (B) |
| Native static properties | loop over the native URLconf: with `REFRESH_COOKIE` and `CENTRAL_SESSION_COOKIE` on, no `Set-Cookie`; a cookie alone never authenticates refresh, logout, workspaces, start; `Origin` / each `Sec-Fetch-*` → 403; no installation → 400; flag off → 404 (C) |
| Native flows | login + 2FA, e-mail verify, register, password change, refresh, logout by refresh with expired access, central → native pass → redemption (+ TOTP challenge), sessions list marks `current` and shows web and native (C) |
| Cross-channel | every row of §5.7 (C) |
| Throttles | installation bucket tightens; native refresh scope; IP bucket shared with web (C) |
| Web regression | the whole existing suite, the central tests and `cd clients/web && npm run check` unchanged except the `fields` test (A–C) |
| Template | re-render `example/`, `./start test`; native routes mounted and 404 by default (C) |

Each test file stays under 150 lines: one feature per file
(`tests/accounts/test_session_*.py`, `tests/native/test_*.py`).

## 14. Stages

### Stage A: web fixes 5a–5e

Decisions: D9, D10 (web half), D11, D12 (without the native URLconf).

| Files | |
|---|---|
| `accounts/models/passkey_handle.py` (new), `models/__init__.py`, `migrations/0005_passkey_handle.py`, `0006_backfill_passkey_handles.py` | 5a |
| `accounts/services/passkeys/handles.py` (new), `ceremonies.py`, `assertions.py`, `__init__.py` | 5a |
| `accounts/api/views/invitations.py` | 5b |
| `central/models/entry_pass.py`, `migrations/0007_entry_pass_bind.py`, `central/services/pass_binding.py` (new), `services/passes.py`, `api/views/workspaces.py`, `api/views/staff.py`, `api/views/enter.py`, `central/conf.py`, `central/checks.py`, `services/support.py` (pass issue takes the bind) | 5c |
| `central/api/serializers/` (package: `__init__.py`, `input.py`, `output.py`), `accounts/api/serializers/responses.py` (new), `accounts/api/openapi.py` (new), `accounts/api/schema.py`, the auth and central views (decorators, `authentication_classes = []`) | 5d |
| `core/api/__init__.py`, `core/api/exceptions.py` (new), `settings/rest.py`, `accounts/api/views/base.py` (shared error response) | 5e |
| `clients/web/src/core/errors.ts`, `clients/web/tests/errors.test.ts` | 5e |
| `locale/pt_BR` of accounts, central, core | new strings |
| tests listed in §13 (A) | |
| `docs/accounts.md`, `docs/central.md`, `docs/frontend.md` (+ pt-BR), `CHANGELOG.md` | |

CHANGELOG "Upgrade (projects)": run `migrate_schemas` (handles backfill); 401/400
bodies gain `code`/`fields` (branch on the new codes); anonymous auth routes ignore a
stale bearer; lost passkeys must be registered again; pass-binding cookie needs the
workspace to be same-site with the central host (custom domains stay unbound).

#### As implemented (deviations from the plan above)

- 5b: by **subdomain** the link keeps the request's host instead of
  `workspace_url`, which rebuilds `<slug>.<BASE_DOMAIN>` and would drop a custom
  host the admin is on; `path` and `both` use `workspace_url`
  (`accounts/api/views/invitations.py: link_origin`).
- 5c: a **single-label** base domain (`localhost`) is also left unbound (browsers do
  not share a `Domain=localhost` cookie reliably, and local development must not
  break). The pending cookie travels from `bind()` to `attach()` on a request
  attribute, never in the body: a view that forgets `attach()` fails closed. The
  cookie value is `<nonce>.<mac>`, the MAC (`salted_hmac`, `SECRET_KEY`) over the
  minting owner (`central:<session pk>` or `staff:<user pk>`) and the nonce; only a
  value issued to the same owner is reused. Reusing any value the request carried,
  as planned, let a script plant a known value with `document.cookie` (or one from
  the attacker's own browser) before the first mint and redeem the pass elsewhere.
- 5d: the decorators live in a package, `accounts/api/openapi/` (`errors.py`,
  `auth.py`), the account response serializers in
  `accounts/api/serializers/responses.py` (with `ErrorSerializer`) and
  `serializers/config.py`. The contract helper is `tests/openapi_helpers.py`.
  `passkey/register/complete/` and `passkey/credentials/` are documented too.
- 5e: the shared response builder is `tripaulx.core.api.service_error_response`
  (`AccountsErrorMixin` calls it; the handler imports `AccountsError` lazily, so
  `core` has no import-time dependency on `accounts`); the envelope rules are pure
  functions in `core/api/envelope.py`. `Http404` and Django's `PermissionDenied`
  are converted before DRF's handler so they get `not_found`/`permission_denied`.
  The hand-built error answers of `ai`, `backlog` and `legal` (which never reach
  the handler) carry a `code` too (`invalid`, `not_found`, `unavailable`); two
  field errors of `ai` now raise `ValidationError`.
- Tests: `tests/migration_helpers.historical()` writes rows with the model as an
  older migration knew it (the central data-migration test needed it once
  `EntryPass` gained a column).

### Stage B: session families and revocation (web)

Decisions: D2–D5 (web values), D6 (web only), D8, D13.

| Files | |
|---|---|
| `accounts/models/auth_session.py` (new), `models/__init__.py`, `migrations/0007_auth_session.py` | model |
| `accounts/services/sessions/` (new package): `__init__.py`, `client.py` (web `ClientInfo`), `issue.py` (open, pair, lifetimes), `refresh.py` (§3.4), `revoke.py`, `state.py` (§4.2), `legacy.py` (§9) | logic |
| `accounts/services/tokens.py` (claims, `tokens_for`/`refresh_for` open sessions, `blacklist_all` wrapper), `services/passwords.py`, `services/login/flow.py`, `services/members.py` (unchanged call), `central/api/views/enter.py` (support session) | wiring |
| `accounts/api/authentication.py` (state check) | access revocation |
| `accounts/api/views/session.py` (refresh through the service, logout `everywhere`), `api/views/sessions.py` (new: list, delete, revoke-others), `api/serializers/sessions.py` (new), `api/urls.py`, `api/views/__init__.py` | endpoints |
| `accounts/conf.py`, `settings/rest.py` (`auth_sessions`), `accounts/checks.py` (new), `accounts/apps.py`, `accounts/signals.py`, `accounts/personal_data.py`, `accounts/admin/sessions.py` (new), `accounts/admin/__init__.py` | settings, signals, purge, admin |
| `core/testing/cases.py` | test helper opens a session |
| tests listed in §13 (B), updated existing tests | |
| `docs/accounts.md`, `docs/privacy.md` (+ pt-BR), `CHANGELOG.md` | |

CHANGELOG "Upgrade (projects)": `migrate_schemas`; nobody is logged out; set a shared
cache (Redis) if not yet; `APP_WEB_SESSION_MAX_DAYS` (30) caps web sessions;
`tokens_for`/`refresh_for` now open a session; `SESSION_LEGACY_TOKENS` will default to
`False` next minor; code that minted tokens with SimpleJWT directly must use
`tokens_for`; a rolling deploy is safe.

#### As implemented (stage B)

- Modules: besides the planned ones, `sessions/decode.py` (reading a presented
  refresh token; the blacklist check is per path), `rotation.py` (rotate, touch,
  `rotate_current` for the password change) and `logout.py` (`logout`,
  `logout_everywhere`, `sid_of`). `lifetimes.py` holds the per-channel lifetimes;
  native values fall back to the web ones until stage C adds their keys.
- Revocation (§4.2): the cached state is **deleted at once** and "revoked" is
  written on commit. Writing only on commit left a window, inside the revoking
  transaction, where a cached "active" kept answering; deleting first closes it
  (a reader that misses before the commit is overwritten by the commit). A
  reader caches "active" with `cache.add`, never over a value already there: a
  row read just before the commit cannot overwrite the "revoked" the commit
  wrote. The UPDATE only touches rows still live, so a concurrent revocation
  keeps its reason and the signal is sent once.
- Reuse outside refresh: the native logout and the adoption of a legacy token
  share `sessions/reuse.py`. A stale generation on `logout/` (or a legacy token
  again after the grace window) revokes its family as `reuse` and reports it;
  it never proves identity for `everywhere`.
- `legacy_jti` is a conditional **unique** constraint (not only an index): two
  concurrent adoptions of one legacy token race on it, and the loser reads the
  winner's session. The legacy grace window counts from the adoption
  (`created_at`).
- `session_revoked` sends `user_id` (not `user`): one call may cover several
  users (the admin action). `refresh_reuse_detected` sends `user_id`,
  `session_id`.
- A blacklisted token with a `sid` (rotated by the previous release) answers
  `token_not_valid`; an expired refresh JWT answers `session_expired`.
- `tokens.access_for(user, request=None, **claims)` opens an access-only session
  (method `internal`); the backlog playground uses it instead of `refresh_for`, so
  a page view no longer leaves a 30-day session behind. The staff support session
  is access-only with method `support`. If a project turns `CHECK_REVOKE_TOKEN` on,
  new tokens still carry its claim.
- Password change by a token without `sid` (legacy) opens a new session (method
  `password`) instead of rotating.
- `tripaulx.W002` is a deploy check (`check --deploy`) and only for
  `LocMemCache`: `DummyCache` caches nothing, so it is never stale.
- The refresh cookie's `Max-Age` is `exp - iat` of the token (exact for a new
  token, the remaining time for a grace re-issue).
- `token/refresh/` is an SDK `APIView` that keeps SimpleJWT's
  `WWW-Authenticate` header (without it DRF turns a refused token into 403).
- Template: only `APP_WEB_SESSION_MAX_DAYS` (`.env` examples and
  `base_parts/tripaulx.py.jinja`) moved into stage B.
- Concurrency test: under `django_db`, every committed query runs in worker
  threads with their own connections (a `TransactionTestCase` flush would delete
  the test tenant of the other tests).

### Stage C: native routes, client kind, lifetimes, template, docs

Decisions: D1, D6 (native), D7, D10 (native half), D14, native values of D5.

| Files | |
|---|---|
| `accounts/api/native/` (new package): `__init__.py`, `base.py` (`NativeMixin`, `NativeAutoSchema`), `views.py` (factory, native refresh and logout), `throttling.py`, `schema_urls.py`; `accounts/api/urls_native.py` (new) | native accounts routes |
| `accounts/services/sessions/client.py` (native headers), `issue.py` (native lifetimes and `NativeSession` payload), `accounts/api/views/base.py` (payload by channel) | |
| `accounts/models/trusted_device.py`, `migrations/0008_trusted_device_installation.py`, `services/trusted_devices.py` | installation binding |
| `central/models/central_session.py`, `central_device.py`, `entry_pass.py`, `migrations/0008_native_clients.py` | client kind + installation |
| `central/services/sessions.py`, `devices.py`, `passes.py`, `flow.py`, `central/conf.py`; `central/api/views/native.py` (new), `central/api/urls_native.py` (new), `central/api/urls_native_workspace.py` (new) | native central |
| `vault/pii/normalize.py` (`installation` normalizer) | |
| `settings/rest.py` (rates), `accounts/conf.py` (native keys), `accounts/api/views/config.py` (`native_api_enabled`) | |
| `tests/project/urls.py`, `urls_public.py`; `tests/native/` (new) | |
| template: `config/urls.py`, `config/urls_public.py`, `base_parts/rest.py.jinja`, `base_parts/tripaulx.py.jinja`, `.env.example.jinja`, `.env.prod.example.jinja`, `docs/frontend.md` (+ pt-BR), `CLAUDE.md.jinja` | |
| `docs/mobile.md`, `docs/pt-BR/mobile.md` (new), `docs/accounts.md`, `docs/central.md`, `docs/routing.md` (+ pt-BR), `README.md`/`README.pt-BR.md` (one line), `CHANGELOG.md` | |

CHANGELOG "Upgrade (projects)": `migrate_schemas`; add the four native includes to
the URLconfs; `CORS_URLS_REGEX` excludes `/api/native/`; set `APP_NATIVE_API=1` only
with a shared cache; new env keys.

#### As implemented (stage C)

- Module layout of `accounts/api/native/`: `base.py` holds only `NativeMixin`;
  `schema.py` has `NativeSchemaMixin` and `document()`, which layer the native
  headers, the tag, the native success shapes and the common refusals (400,
  403, 404, 429) on top of the web view's own documentation, per HTTP method
  (instead of a `NativeAutoSchema` class); `views.py` has the `native()` factory
  and the native refresh and logout views; `auth.py` builds the native account
  views; `openapi.py` documents refresh and logout. The native shapes live in
  `accounts/api/serializers/native.py` (`NativeTokensResponse`,
  `NativeSessionResponse`, `NativePasswordChangedResponse`,
  `NativeRegistrationResponse`, `NativeEnterResponse`).
- Central: one abstract model, `central/models/client.py` (`ClientFields`),
  gives `client_kind` and `installation` (with database defaults `web` and
  `""`) to `CentralSession`, `CentralDevice` and `EntryPass`.
  `central/services/installations.py` (`fields`, `matches`, `lookup`) is the
  only place that compares a row with the request; it accepts every candidate
  index of the installation id, so a rotation of the global pepper does not
  sign apps out.
- `NativeMixin.get_authenticate_header` always answers a `Bearer` challenge, so
  a refused credential on an anonymous native route stays 401 (DRF turns a 401
  without `WWW-Authenticate` into 403).
- `InstallationRateThrottle` keys by the installation's blind index (workspace
  scope), never the id; a project whose `DEFAULT_THROTTLE_RATES` leaves out
  `native_installation` gets 60/min.
- Native `logout/` ends the family of the refresh token given (any generation,
  same installation only) and the bearer's session; it answers 204 even for an
  unknown token, and 401 `not_authenticated` only for `everywhere` without a
  valid credential.
- System check: `tripaulx.W002` (per-process cache) is a warning only when
  `NATIVE_API_ENABLED` is on; otherwise it is the note `tripaulx.I002`, so a
  single-process deploy without Redis still passes `check --deploy` with
  warnings as errors.
- Tests: `tests/native/` (static properties by a loop over the native
  URLconf with every cookie mode on, refusals, login and second factor,
  lifetimes, rotation, grace and reuse, every row of §5.7, logout, sessions,
  central to native redemption, throttle, the native schema with
  `--validate --fail-on-warn`); the template's `tests/test_native.py` checks
  that the routes are mounted, off by default, and that an app signs in
  without a cookie.
- Not native in this stage, as planned: passkeys, invitation acceptance,
  signup, central passkey unlock and platform staff entry.

### Stage 2 (0.14.0): associated domains, native passkeys, links, versions

Out of this design's scope (D15), done afterwards: `MOBILE_APPS` and the two
`.well-known` files, native passkey routes (workspace and central) that accept
only the origins the apps sign, `WEBAUTHN_REQUIRE_UV`, native invitation
acceptance by link, password reset and signup, and `NATIVE_MIN_VERSIONS` (426
`client_update_required`). How to use them: `docs/mobile.md`; what changed:
`CHANGELOG.md` 0.14.0. Stage 3 (attestation, key-bound refresh) followed in 0.15.0; see
`docs/mobile.md` (device keys, app attestation).

## 15. Risks

| Risk | Mitigation |
|---|---|
| Grace window lets a thief holding the previous token get the current one | short windows (30 s / 60 s), native installation match, reuse outside the window revokes; stage 3 adds key binding |
| A native retry after more than 60 s signs the user out | documented: retry at once with backoff under 60 s; a lost answer after that means signing in again |
| Revocation delay without a shared cache | system check warning; DB fallback bounds it to 60 s |
| Web absolute maximum signs long-lived tabs out monthly | 30 days, configurable, announced in the CHANGELOG; adopted sessions start counting at upgrade |
| Pass binding skipped for custom domains and body mode | documented; native passes bound by installation |
| Error bodies gain `code`/`fields`; derived 401 code changes | additive keys; CHANGELOG lists the new codes; kit tolerant |
| Anonymous auth views stop authenticating | intended (stale bearer no longer breaks login); views do not read `request.user` there (verified per view during A) |
| Installation id is not secret | stated in `docs/mobile.md`; it detects misuse, not theft |
| CGNAT throttling | native refresh scope 600/min per IP; login stays on the shared web budget on purpose; projects tune rates |
| Legacy acceptance kept forever by accident | `SESSION_LEGACY_TOKENS` flips next minor (CHANGELOG commitment) |
| Lost passkeys from the old handle collision | not recoverable; CHANGELOG note |
| Hybrid apps (WebViews) refused on native routes | documented: they use the web routes |

## 16. Found while designing (not in scope)

- `core/throttling.py`: authenticated throttles key by `request.user.pk`, which
  repeats in every schema, so "user 1" of every workspace shares one bucket.
  Proposed: ident `<schema>:<pk>`. Small, separate change. **Fixed** after
  0.11.0: signed-in clients are keyed by `<schema>:<user id>`
  (`core.throttling.user_ident`).
- The registration challenge key collision is fixed with 5a (§6.1).
