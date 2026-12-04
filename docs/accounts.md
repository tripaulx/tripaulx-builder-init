# Accounts, signup and e-mail

`tripaulx.accounts` covers workspace signup, self-service account registration,
login with a second factor (mandatory by default), authenticator apps (TOTP), passkeys, recovery codes, trusted devices,
password reset and change, workspace members and invitations.
`tripaulx.mail` sends the e-mails through Mailgun. Native iOS and Android apps
use the same flows under `/api/native/v1/`: see [mobile](mobile.md).

Portuguese version: [pt-BR/accounts.md](pt-BR/accounts.md).

## Wiring

The project template already does all of this.

```python
# config/settings/base_parts/rest.py
from tripaulx.settings.rest import rest_framework, simple_jwt, spectacular

REST_FRAMEWORK = rest_framework()  # TenantJWTAuthentication, throttles
SIMPLE_JWT = simple_jwt(get_env("JWT_SIGNING_KEY", ""))  # empty: SECRET_KEY
SPECTACULAR_SETTINGS = spectacular("Acme API")  # docs for admins only
```

```python
# config/urls.py (workspaces)
(path("api/auth/", include("tripaulx.accounts.api.urls")),)
(path("api/workspace/", include("tripaulx.accounts.api.urls_workspace")),)
(path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),)

# config/urls_public.py (apex domain)
(path("api/auth/", include("tripaulx.accounts.api.urls_public")),)  # signup
(path("api/auth/", include("tripaulx.accounts.api.urls")),)
(path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),)
```

`tripaulx.settings.apps` installs `rest_framework`, `drf_spectacular`,
`corsheaders`, `rest_framework_simplejwt.token_blacklist` (in every schema,
next to the users) and `tripaulx.mail` (public schema only).

## Flows

### Signup (public schema)

1. `POST /api/auth/signup/` with
   `{email, full_name, password, password_confirm, workspace_name, slug?}`.
   The full name is split into `first_name` (first word) and `last_name`
   (the rest).
   Without `slug`, it is derived from the name (`Acme Ltda` → `acme_ltda`).
2. The SDK validates the slug (reserved words, pattern, availability) and the
   password (see [Password rules](#password-rules)), then creates the `Workspace`, its schema (all tenant migrations)
   and the `Domain` `<slug>.<BASE_DOMAIN>` in a single transaction.
3. Inside the new schema it creates the owner (`role=owner`,
   `email_verified=False`) and e-mails the verification code.
4. The answer is `201` with `workspace_slug`, `workspace_name`,
   `workspace_domain`, `workspace_url`, `api_url`, `email`,
   `email_verification_required` and `session` (`null` while the e-mail must
   be verified).
5. Signals: `tripaulx.tenants.signals.workspace_created` (after commit) and
   `tripaulx.accounts.signals.user_signed_up`.

Creating a schema takes about one second with the SDK apps; it grows with the
project's tenant migrations. Signup is guarded by `SIGNUP_ENABLED` and by the
`auth_register` throttle.

`GET /api/auth/workspaces/<slug>/` (public schema, anonymous, throttle
`auth_lookup`) answers the "which workspace?" and "is this address free?"
screens: `{slug, exists, available, name, reason, workspace_url, api_url}`.

### Registration (inside a workspace)

Signup creates a workspace. Registration adds a person to the workspace being
visited, without an invitation: it is meant for consumer products (a portal
whose visitors create accounts) and is **off by default**.

1. `POST /api/auth/register/` with
   `{email, full_name, password, password_confirm, profile?, ...extra fields}`.
2. The SDK validates the person and the password, the profile and its extra
   fields, then creates the user with `role=member` and e-mails the
   verification code.
3. The answer is `201` with `email`, `profile`, `email_verification_required`
   and `session`. The person confirms the code on `email/verify/`, which logs
   them in.
4. An e-mail that already has an account answers `400` with `field: "email"`.
   If that account is still unverified, a new code is sent and the answer
   carries `email_verification_required: true`, so the client opens the code
   screen. The first password is never replaced.
5. Signal: `tripaulx.accounts.signals.user_registered` (`user`, `profile`,
   `extra`).

**Profiles** are the kinds of account a person chooses from. Extra fields are
fields of the project's `User` model and are validated by the model field
itself (type, length, validators), so the rule lives in one place:

```python
# users/models.py
from tripaulx.vault.pii.fields import PersonalTextField


class User(AbstractTripaulxUser):
    phone = PersonalTextField(max_length=20, blank=True, validators=[validate_phone])
    account_type = models.CharField(max_length=16, blank=True)


# config/settings/base_parts/tripaulx.py
TRIPAULX = {
    "REGISTRATION_ENABLED": True,
    "REGISTRATION_PROFILES": {
        "buyer": {},
        "owner": {"required": ("phone",)},
        "broker": {"required": ("phone",), "fields": ("license",)},
    },
    "REGISTRATION_FIELDS": ("phone",),  # optional for every profile
    "REGISTRATION_PROFILE_FIELD": "account_type",  # where the key is stored
}
```

A field that holds personal data (a phone, a document) is a
`PersonalTextField`, encrypted at rest; see [privacy](privacy.md).

With profiles configured, `profile` is required and must be one of the keys.
Fields a profile does not list are ignored. Registration never writes `role`,
`is_staff`, `is_superuser`, `email_verified` or the other access fields:
naming one of them in the settings raises `ImproperlyConfigured`.

Roles and profiles are different things. The role (`owner`, `admin`,
`member`) is the permission inside the workspace; the profile is what kind of
customer the person is. Registered people are always members.

### What a client needs first

`GET /api/auth/config/` (anonymous, every schema) returns the flags a client
reads before rendering its screens: `signup_enabled`, `registration_enabled`,
`registration_profiles` (key, required and optional fields),
`registration_fields`, `email_verification_required`, `email_available`
(whether sent e-mail reaches anyone), `mfa_policy`, `base_domain`,
`workspace_origin_template` (`https://{subdomain}.example.com`),
`workspace_routing`, `workspace_url_template`, and how a browser front end
keeps its sessions: `central_login_enabled`, `central_session_cookie` and
`refresh_cookie`; and `native_api_enabled` (the native routes answer).

### Errors

Every error answers `{detail, code, ...}`. `detail` is the translated message;
`code` is stable and is what clients branch on. The SDK `EXCEPTION_HANDLER`
(`tripaulx.core.api.exception_handler`, set by `rest_framework()`) gives every
error of every view a `code`, adding keys and never removing one:

| Code | Status | When |
|---|---|---|
| `invalid` | 400 | serializer validation, or a generic refusal of a service |
| `parse_error`, `unsupported_media_type` | 400, 415 | a body that is not JSON (or not the declared type) |
| `installation_id_required` | 400 | a native route without a valid `X-Installation-Id` ([mobile](mobile.md)) |
| `ticket_expired`, `invalid_code`, `totp_failed`, `passkey_failed`, `passkey_unavailable`, `password_rejected` (with `field`), `membership_rejected` | 400 | the account flows |
| `not_authenticated` | 401 | no bearer where one is required |
| `authentication_failed`, `token_not_valid` | 401 | a bad bearer; a malformed, expired or foreign token (SimpleJWT) |
| `invalid_credentials`, `pass_refused`, `invalid_password` | 401 | the login and the central login |
| `session_revoked` | 401 | the session ended (signed out, revoked, password changed, refresh token reused, user inactive); also on an access token of such a session |
| `session_expired` | 401 | the session reached its maximum age or its refresh token expired; the central session ended |
| `permission_denied` | 403 | a permission class refused |
| `browser_not_allowed` | 403 | a browser (`Origin` or `Sec-Fetch-*`) called a native route |
| `passkey_required`, `email_verification_required`, `login_forbidden`, `password_required`, `forbidden` | 403 | the account flows |
| `not_found` | 404 | unknown object, or an endpoint that does not exist here (a native route while `NATIVE_API_ENABLED` is off) |
| `method_not_allowed`, `not_acceptable` | 405, 406 | |
| `throttled` | 429 | a DRF throttle, with `retry_after` (seconds) and `Retry-After` |
| `locked`, `too_many_codes`, `code_locked` | 429 | lockouts, with `retry_after` and `Retry-After` |
| `server_error` | 500 | an unexpected error with `DEBUG` off |

Validation errors keep the DRF field keys at the top level and add `code`
(`invalid`), `detail` (the first message) and `fields` (`{field: [messages]}`).
A field named `code`, `detail` or `fields` only appears inside `fields`, so read
the messages there. An unexpected error is logged (redacted) and still sent
to `got_request_exception`, so error trackers see it; with `DEBUG` on it
propagates as before. A project that sets its own `EXCEPTION_HANDLER` keeps
`{detail, code}` for the SDK's own errors (the account views do it themselves).

The anonymous routes (login and its steps, passkey login, e-mail verification,
password reset, registration, signup, invitation acceptance, the workspace
lookup and the configuration) take no bearer: a stale `Authorization` header is
ignored there instead of answering 401.

### OpenAPI

Every auth and central endpoint documents its request, its 2xx answer (with
`oneOf` where a step answers a challenge or a session) and its errors (the
`Error` component, with the codes of each status in the description). The SDK
test-suite generates both URLconfs with
`manage.py spectacular --validate --fail-on-warn`, so a generated client of the
login and central flows matches the server. In cookie mode the `refresh`,
`session` and `device_token` fields are absent from the bodies (they are
optional in the schema).

### E-mail verification

`POST /api/auth/email/verify/` with `{email, code}` marks the address as
verified and returns the tokens (the code is the proof of the inbox).
`POST /api/auth/email/resend/` sends a new code; the answer is always the
same, whether the account exists or not.

With `EMAIL_VERIFICATION_REQUIRED` off (for example while there is no e-mail
provider), signup and registration create the account already verified, send
no code and answer with `session` (`access`, `refresh`, `user`); login no
longer asks unverified accounts for the code.

### Login and the second factor

1. `POST /api/auth/login/` with `{email, password, device_token?}`.
   - Wrong credentials: `401`.
   - Passkey-only account (correct password): `403` with `passkey_required`.
   - Unverified e-mail: `403` with `email_verification_required` (a code is
     sent).
   - A valid `device_token` (trusted device) skips the second factor and
     returns the tokens.
   - Otherwise: `{mfa_required, ticket, mfa_method}`. `mfa_method` is `totp`
     when the authenticator app is confirmed (no e-mail is sent), else
     `email` (with `masked_email`).
2. `POST /api/auth/login/verify/` with `{ticket, code, trust_device?,
   device_label?}`. The `code` field accepts the app code, the e-mailed code
   or a recovery code. With `trust_device`, the answer carries
   `device_token` and `device_token_max_age`.
3. `POST /api/auth/login/resend/` with `{ticket}` sends a new e-mail code
   (never for app users; same answer in every case).

The ticket is signed, expires after `LOGIN_TICKET_TTL_SECONDS` and is bound
to the schema. Privileged accounts (owner, admin, staff) without an app or a
passkey get `mfa_setup_required: true` in the user payload so clients can ask
them for a strong factor.

`MFA_POLICY` decides who gets the second step:

| Value | Who must pass a second factor |
|---|---|
| `always` (default) | Everyone |
| `privileged` | Staff, owners and admins; other users log in with the password |
| `optional` | Nobody |

Whatever the policy, a user who turned an authenticator app on is always
asked for it, and an unknown value counts as `always`. When no second factor
is due, `login/` answers with the tokens at once and the
`user_logged_in_2fa` signal reports `method="password"`.

### Tokens bound to the workspace

Every JWT carries a `schema` claim. `TenantJWTAuthentication` refuses a token
issued in another schema (user ids repeat across schemas), and so do refresh
and logout (`TenantRefreshToken`). Refresh has its own throttle (`auth_refresh`).

### Sessions

Every sign-in opens one `AuthSession` (in the schema where the account lives):
one per device, the **family** of its refresh tokens. Each token carries the
session id (`sid`) and the refresh token its generation (`gen`).

| | Web | Native app ([mobile](mobile.md)) |
|---|---|---|
| Access token | 30 minutes (`SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]`) | 15 minutes (`SESSION_NATIVE_ACCESS_SECONDS`, template: `APP_NATIVE_ACCESS_MINUTES`) |
| Refresh token: the session ends when unused this long | 12 hours (`SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]`) | 30 days (`SESSION_NATIVE_IDLE_SECONDS`, `APP_NATIVE_REFRESH_DAYS`) |
| Session: absolute maximum, never renewed past it | 30 days (`SESSION_WEB_MAX_AGE`, template: `APP_WEB_SESSION_MAX_DAYS`) | 90 days (`SESSION_NATIVE_MAX_AGE`, `APP_NATIVE_SESSION_MAX_DAYS`) |
| Grace of the previous refresh token | 30 seconds (`SESSION_REUSE_GRACE_SECONDS["web"]`) | 60 seconds (`["native"]`) |

A session belongs to its channel: a web refresh token presented on a native
route, or a native one on a web route, revokes its session
(`cross_channel`), and a native refresh token presented by another
installation revokes it too (`installation_mismatch`). Access tokens work on
every bearer route, whatever the channel.

Before sessions a web session renewed forever while refreshed every 12 hours;
now a browser signs in again after 30 days. Raise `APP_WEB_SESSION_MAX_DAYS`
to keep longer sessions. A refresh token's `exp` and the refresh cookie's
`Max-Age` never go past the session's maximum.

**Refresh** (`POST token/refresh/`) locks the session row and:

- rotates the current generation (`gen + 1`) and answers the new pair;
- answers the previous generation, inside the grace window, with the *current*
  pair again (two tabs, a retried request): both converge on one token;
- revokes the whole session for anything older, a copy someone kept, and
  answers 401 `session_revoked`. The `refresh_reuse_detected` signal fires and
  the workspace's audit trail records `auth.refresh_reuse`.

A client keeps only the latest refresh token it received and never retries a
refresh with an old one after the grace window.

**Revocation is immediate.** `TenantJWTAuthentication` also refuses an access
token whose session ended (401 `session_revoked`). The state of a session is
cached (`SESSION_STATE_CACHE_SECONDS`, 60): a revocation drops it at once and,
on commit, writes "revoked" for as long as an access token lives. With a shared
cache (Redis) every process refuses the token at once; with a per-process
cache (`LocMemCache`) the others find out within 60 seconds, and
`check --deploy` says so: a note (`tripaulx.I002`), or a warning
(`tripaulx.W002`) when the native API is on. When the cache fails, the database
answers. SimpleJWT's `CHECK_REVOKE_TOKEN` stays off: the session check covers
password changes and every other ending.

| What ends sessions | Which | `revoked_reason` |
|---|---|---|
| `POST logout/` | the bearer's session and the family of the refresh token given (body or cookie) | `logout` |
| `POST logout/` with `{"everywhere": true}` | all of the user's | `logout_everywhere` |
| Native `POST logout/` | the family of the refresh token given and the bearer's, if any (a token older than the current generation, outside the grace window, is a reuse: `reuse`, reported as on refresh) | `logout` |
| `DELETE sessions/<id>/` | that one, the caller's own (the current one = logout) | `revoked` |
| `POST sessions/revoke-others/` | all but the bearer's | `revoked_others` |
| Password change | all but the current one, which rotates | `password_changed` |
| Password reset | all | `password_reset` |
| Member deactivated, partner seat revoked | all | `deactivated` |
| Refresh token reused (an old generation, or a legacy token again after the grace window) | that session | `reuse` |
| Refresh token of the other channel, or of another installation | that session | `cross_channel`, `installation_mismatch` |
| Refresh of an inactive user | that session | `inactive` |
| Admin action "Revoke the selected sessions", or deleting a session in the admin | the selected | `admin` |

Each revocation sends `session_revoked` (`user_id`, `session_ids`, `reason`).
A session already revoked keeps its first reason: two revocations racing for
one row never overwrite each other, and the signal is sent once.

`GET sessions/` lists the caller's live sessions (paginated, most recent
activity first): `{id, client_kind, device_name, app_version, user_agent,
ip_hint, method, created_at, last_seen_at, expires_at, current}`. The
access-only tokens the SDK hands itself (`tokens.access_for`, method
`internal`, such as the backlog playground's) are not listed: they are not a
device. `ip_hint`
masks the address (`203.0.113.x`, an IPv6 `/48`); `current` marks the
session of the request. `DELETE sessions/<id>/` answers 204, or 404 for a
session that is not the caller's or not live; `POST sessions/revoke-others/`
answers `{revoked: n, legacy_remaining}`. Both use the `auth_sessions`
throttle (30/min). `legacy_remaining` is `true` when the caller's access token
is from before sessions and the user still has refresh tokens from then: one
of them is the caller's, so none was blacklisted. Refresh (which adopts the
token into a session) and ask again.

Code that signs someone in outside the login flows opens a session too:
`tokens.tokens_for(user, request=None)` returns a pair,
`tokens.refresh_for(user)` a refresh token (its `access_token` property gives
the access token), `tokens.access_for(user)` an access token alone whose
session ends with it. Do not mint tokens with SimpleJWT directly: they carry
no session and are refused (unless `SESSION_LEGACY_TOKENS` is on).

**Tokens from before sessions.** Since 0.13.0 a token without `sid` is
refused (`401 session_revoked`). A project upgrading from 0.10.x or older can
turn `SESSION_LEGACY_TOKENS` on to avoid a mass logout, and off again once
those tokens expired (12 hours, the refresh lifetime). While it is on, an access token
issued before sessions (no `sid`) is accepted until it expires, and a refresh
token without `sid` is adopted on its first refresh: a new session
(method `legacy`) remembers its `jti`, the old token is blacklisted, and a
second request with it inside the grace window gets the same session. After
the window the token is refused and the adopting session revoked as a
`reuse` (signal and audit as on refresh): one of the two holders kept a copy. The
SimpleJWT blacklist app stays installed for these tokens and
`flushexpiredtokens`.

### Refresh token in a cookie

By default the refresh token is in the JSON body and the client stores it.
With `REFRESH_COOKIE` on (`APP_REFRESH_COOKIE=1`), every answer that would
carry a refresh token puts it in a cookie instead, and `token/refresh/` and
`logout/` read it from there. For a browser front end this keeps the token out
of reach of scripts.

- The cookie is `HttpOnly`, `Secure` and `SameSite=Strict`, and lasts as long
  as the refresh token in it (`exp - iat`).
- Its path is the root of the workspace: `/` on the workspace's own hostname,
  `/w/<id>/` when workspaces are routed by path. The browser only sends it to
  that workspace.
- The public schema (platform staff) names it `<REFRESH_COOKIE_NAME>_public`
  (`tpsdk_refresh_public` by default). In path mode its cookie (path `/`) is
  also sent to every `/w/<id>/`; with one name for both, the server would
  keep a single value and a staff member signed in on the public schema would
  lose their workspace session. A public cookie set before this name existed
  is still read on the public schema and replaced by the new one on the next
  refresh; and when a name arrives twice, the first value (the most specific
  path) counts.
- The system check `tripaulx.E001` refuses settings where two SDK cookies
  share a name (`REFRESH_COOKIE_NAME`, its public form,
  `CENTRAL_SESSION_COOKIE_NAME`, `CENTRAL_DEVICE_COOKIE_NAME`).
- A request with an `Origin` must come from the same origin, or from one in
  `CORS_ALLOWED_ORIGINS` or `CSRF_TRUSTED_ORIGINS`. Other origins are treated
  as having no cookie.
- The access token is still returned in the body and sent as a bearer token.

### Authenticator app (TOTP)

Hand-written RFC 6238 (checked against the RFC vectors), 6 digits, 30-second
steps, one step of tolerance, anti-replay. The secret is stored encrypted.

- `POST /api/auth/totp/setup/` returns `secret`, `otpauth_uri` and `qr_svg`
  (only here); `DELETE` cancels a pending setup.
- `POST /api/auth/totp/confirm/` with the first code activates it and returns
  9 recovery codes, shown once.
- `POST /api/auth/totp/disable/` needs an app code or a recovery code.
- `GET /api/auth/totp/` returns the status.

### Recovery codes

Format `XXXXX-XXXXX` without look-alike characters, stored as hashes, single
use. A new list burns the previous one. `GET /api/auth/mfa/recovery-codes/`
counts them, `POST` generates a new list (`quantity` 1–20). Operators can
run `manage.py generate_recovery_codes --schema acme --user jane@example.com`.

### Passkeys (WebAuthn)

- Register (logged in): `POST passkey/register/begin/`, then
  `POST passkey/register/complete/` with `{credential, name}`.
- Login: `POST passkey/login/begin/` with an optional `email`, then
  `POST passkey/login/complete/` with `{ticket, credential}`. The e-mail must
  be verified here too.
- Manage: `GET passkey/credentials/`, `PATCH passkey/credentials/<id>/`
  (rename), `DELETE passkey/credentials/<id>/`.
- Passkey-only: `POST passkey/password-login/` with `{disabled: true}`. It
  needs a passkey; it only applies while one exists; the last passkey cannot
  be removed while password login is off.

The RP ID is the request host (each workspace subdomain), unless
`WEBAUTHN_RP_ID` pins a parent domain. Challenges live in the Django cache:
**production with more than one worker needs a shared cache (Redis,
`REDIS_URL`)**, or a "complete" may reach a worker that never saw the
challenge.

The WebAuthn user handle (`user.id`) is 32 random bytes per account
(`PasskeyHandle`), never the primary key: primary keys repeat in every schema,
and with one RP ID for several workspaces (path routing, or a pinned
`WEBAUTHN_RP_ID`) an authenticator would take "user 1" of two workspaces for
the same person and replace one passkey with the other. Passkeys registered
before the handle existed carry the old one (`str(pk)`) and keep working; an assertion
whose `userHandle` is neither the account's handle nor the old one is
refused. Passkeys an authenticator already replaced cannot be recovered: the
person registers them again.

### Trusted devices

`GET /api/auth/devices/` lists the active ones (never the token);
`DELETE /api/auth/devices/<id>/` revokes one. A device token only counts
where it was issued: a browser's token is ignored by a native app and the
other way round, and a native one only works in the same app installation.
Signing a native session out (native `logout/`, or `DELETE sessions/<id>/`)
also stops trusting that installation.

### Passwords

- `POST /api/auth/password/reset/` with `{email}` e-mails a code (silent for
  unknown addresses).
- `POST /api/auth/password/reset/confirm/` with
  `{email, code, password, password_confirm}`.
  The password is validated before the code is consumed; every failure has
  the same message.
- `POST /api/auth/password/change/` with
  `{current_password, new_password, new_password_confirm}` (logged in) returns
  the next generation of the caller's session (same `sid`): store its refresh
  token, the old one stops after the grace window.

Reset and change revoke every trusted device and every session of the user
(the change keeps the caller's own); their access tokens stop at once.

### Password rules

Every place that sets a password requires a matching confirmation and runs the
project's `AUTH_PASSWORD_VALIDATORS` *against the person*: e-mail, first name
and last name. So `UserAttributeSimilarityValidator` rejects a password close
to the user's own data, even at signup, before the user exists. This applies to
signup, password reset, password change, invitation acceptance and
`create_workspace_admin`.

- A mismatch answers `400` with `field: "password_confirm"`; a broken rule
  answers `field: "password"` with the validators' (translated) messages.
- `GET /api/auth/password/rules/` (anonymous) returns `{"rules": [...]}`, the
  validators' help texts in the request language, for forms to show up front.

### The first administrator of a workspace

`manage.py create_workspace_admin --schema <slug>` asks for e-mail, full name
and the password twice. The password is hidden, the rules are shown first and
the question repeats when a rule fails. It creates an owner with a verified
e-mail and Django admin access.
- Options: `--email`, `--full-name`, `--role owner|admin|member`, `--no-superuser`.
- `--password-stdin` reads the password from stdin, for scripts.
- `--if-none` does nothing when the workspace already has an owner.
- `--email-proven`: the operator vouches for the e-mail, so the account is
  listed at the central login at once ([central](central.md#proofs)).
  `./start` always passes it.

In generated projects, `./start setup` runs it with `--if-none` for the first
workspace when it runs in a terminal (onboarding). `./start admin` runs it at
any time.

### Members and invitations (owners and admins)

Permission: `tripaulx.accounts.api.permissions.IsWorkspaceAdmin`.

- `GET /api/workspace/members/`, `GET|PATCH|DELETE
  /api/workspace/members/<id>/` (PATCH `{role}`; DELETE deactivates and ends
  the sessions), `POST /api/workspace/members/<id>/reactivate/` gives a
  deactivated member access again, with the same role.
- `GET|POST /api/workspace/invitations/` (`{email, role, full_name?}`; the name
  prefills the invitee's and is listed), `DELETE /api/workspace/invitations/<id>/`
  revokes, `POST /api/workspace/invitations/<id>/resend/` e-mails it again with a
  new validity (link mode: a new link, the previous one stops working; only an
  owner resends an owner invitation).
- `POST /api/auth/invitations/accept/` (anonymous) with `{token, password,
  password_confirm, full_name?}` (or `first_name?`/`last_name?`) creates the user with a verified e-mail and the
  invited role, and returns the tokens.

Rules: only an owner changes an owner or grants the owner role; the
workspace always keeps one active owner. The invitation link is
`INVITATION_ACCEPT_URL` formatted with the workspace's address and the token:
the request's host by subdomain, the workspace URL (`<app host>/w/<id>`, or its
own domain in `both` mode) when routed by path.

The platform itself can also invite, with no member of the workspace behind
it: `invitations.create_for_platform(email, role, inviter=..., origin=...,
workspace=..., full_name=...)`. It is the system path used when platform staff
[create a partner](partners.md#creating-partners-platform-staff) and invite
its first owner. `invited_by` stays empty, `inviter` is the text the e-mail
shows, and the e-mail leaves after the transaction commits. It is a service
call only, never reachable from a workspace view, so the "only an owner grants
owner" rule of the members is unchanged. An invitation may carry the
`full_name` given by whoever invited; it names the account unless the invitee
types a name when accepting.

### Informative invitations

With the default `INVITATION_MODE = "link"`, whoever reads the invited mailbox
can open the link and create the account: the e-mail is a key. With
`INVITATION_MODE = "informative"` it never is:

- the e-mail (template `invite_notice`) says who invited, to which workspace,
  with which role and for how many days, and names the central login page,
  `INVITATION_ENTRY_URL` (`{origin}` is the public host, `APP_HOST` or else
  `BASE_DOMAIN`, with the scheme and port of the request). No token, no link
  with a token, no code. The invitation row still stores the sha256 of a
  random token (the column is unique and required), but that token is never
  sent anywhere, so nothing can be redeemed with it;
- `POST /api/auth/invitations/accept/` answers 403 `invitation_link_disabled`
  for any token, including links e-mailed before the switch;
- the person goes to the central login, proves the e-mail with a code there,
  and sees the invitation in the workspace list (an entry with `invitation`);
  `POST /api/central/invitations/accept/` takes the full name (required; the
  name typed by whoever invited is offered as a prefill), the new password
  twice and the fields of `INVITATION_FIELDS`. The account is created with a
  verified e-mail and the invited role, and the central login enters it. See
  [central login](central.md#informative-invitations).

It applies to both `create` and `create_for_platform` (the first owner of a
partner workspace).

`INVITATION_FIELDS` names the user-model fields asked on that first access,
with the same rules as [registration](#registration-inside-a-workspace): each
value is validated by the model field, fields that grant access
(`PROTECTED_FIELDS`: the role, staff flags, the e-mail...) are never written,
anything not listed is ignored, and a tax id another account of the workspace
holds answers `field: "tax_id"`, "This value is already in use." exactly like
registration does (so it tells as much as registration already tells), and in
the central login each such answer counts toward the unlock lockout, which
bounds probing. Accepting needs a central session opened by a code typed for
it, not by a trusted device (`code_required`). The
encrypted fields of the base user are the expected ones:

```python
TRIPAULX = {
    "INVITATION_MODE": "informative",
    "INVITATION_ENTRY_URL": "{origin}/sign-in",
    "INVITATION_FIELDS": {
        "required": ("tax_id",),
        "fields": ("display_name", "birth_date"),
    },
}
```

`GET /api/auth/config/` tells front ends `invitation_mode` and
`invitation_fields` (`{required, optional}`). A system check
(`tripaulx.E003`) refuses an unknown mode and a protected or unknown field.
The signals `invitation_issued` and `invitation_closed` (`reason`:
`accepted`, `revoked`, `replaced`) are sent inside the transaction that
stores or closes an invitation; the central login keeps its index with them.

## Endpoint summary

| Method | Path (`/api/auth/` unless noted) | Auth |
|---|---|---|
| GET | `config/` | anonymous |
| POST | `signup/` (public schema) | anonymous |
| GET | `workspaces/<slug>/` (public schema) | anonymous |
| POST | `register/` (`REGISTRATION_ENABLED`) | anonymous |
| POST | `email/verify/`, `email/resend/` | anonymous |
| POST | `login/`, `login/verify/`, `login/resend/` | anonymous |
| POST | `token/refresh/` | refresh token |
| POST | `logout/` (`{refresh?, everywhere?}`) | JWT |
| GET | `me/` | JWT |
| GET | `sessions/` | JWT |
| DELETE | `sessions/<id>/` | JWT |
| POST | `sessions/revoke-others/` | JWT |
| POST | `password/reset/`, `password/reset/confirm/` | anonymous |
| POST | `password/change/` | JWT |
| GET | `password/rules/` | anonymous |
| GET, POST | `mfa/recovery-codes/` | JWT |
| GET / POST, DELETE / POST / POST | `totp/`, `totp/setup/`, `totp/confirm/`, `totp/disable/` | JWT |
| GET / DELETE | `devices/`, `devices/<id>/` | JWT |
| | `/api/native/v1/auth/`: `login/`, `login/verify/`, `login/resend/`, `email/verify/`, `email/resend/`, `register/`, `password/change/`, `token/refresh/`, `logout/`, `sessions/...`, `enter/` | as above; see [mobile](mobile.md) |
| POST | `passkey/register/begin/`, `passkey/register/complete/` | JWT |
| GET / PATCH, DELETE | `passkey/credentials/`, `passkey/credentials/<id>/` | JWT |
| POST | `passkey/password-login/` | JWT |
| POST | `passkey/login/begin/`, `passkey/login/complete/` | anonymous |
| POST | `invitations/accept/` (link mode; 403 `invitation_link_disabled` when informative) | anonymous |
| GET / GET, PATCH, DELETE / POST | `/api/workspace/members/`, `.../<id>/`, `.../<id>/reactivate/` | owner/admin |
| GET, POST / DELETE / POST | `/api/workspace/invitations/`, `.../<id>/`, `.../<id>/resend/` | owner/admin |

## Settings (`TRIPAULX`)

| Key | Default | Meaning |
|---|---|---|
| `APP_NAME` | `"App"` | Brand in e-mails, TOTP issuer and passkey RP name |
| `FIELD_ENCRYPTION_KEY` | `""` | Fernet key; empty derives one from `SECRET_KEY` (dev only) |
| `EMAIL_LOGO_URL` | `""` | Logo at the top of HTML e-mails (PNG; most clients do not show SVG) |
| `EMAIL_LOGO_WIDTH` / `EMAIL_LOGO_HEIGHT` | `46` / `46` | Size the logo is shown at, in px; a square logo gets rounded corners |
| `EMAIL_ACCENT_COLOR` | `"#0f172a"` | Buttons and links of the e-mails (`#rrggbb`) |
| `EMAIL_ACCENT_TEXT_COLOR` | `"#ffffff"` | Text on the buttons; a bad colour or size fails `check` (`tripaulx.E004`) |
| `OTP_LENGTH` | `6` | Digits of e-mail codes |
| `OTP_TTL_SECONDS` | `600` | Lifetime of e-mail codes |
| `OTP_MAX_ATTEMPTS` | `5` | Wrong guesses before a code dies |
| `OTP_RESEND_COOLDOWN` | `60` | Seconds between two codes of the same purpose |
| `LOGIN_TICKET_TTL_SECONDS` | `600` | Lifetime of the login ticket |
| `TRUSTED_DEVICE_MAX_AGE` | 30 days | Lifetime of a trusted device |
| `TRUSTED_DEVICE_RETENTION_DAYS` | `30` | Days an expired, switched off or removed trusted device is kept before `purge_personal_data` deletes it |
| `REFRESH_COOKIE` | `False` | Refresh token in an `HttpOnly` cookie instead of the body |
| `REFRESH_COOKIE_NAME` | `"tpsdk_refresh"` | Name of that cookie; the public schema adds `_public` |
| `SESSION_WEB_MAX_AGE` | 30 days | Absolute maximum age of a web session (seconds) |
| `SESSION_REUSE_GRACE_SECONDS` | `{"web": 30, "native": 60}` | Window in which the previous refresh token still gets the current pair |
| `SESSION_STATE_CACHE_SECONDS` | `60` | How long a request trusts the cached state of its session |
| `SESSION_RETENTION_DAYS` | `30` | Days an ended session is kept before `purge_personal_data` deletes it |
| `SESSION_LEGACY_TOKENS` | `False` | Accept tokens issued before sessions (no `sid`); only to upgrade from 0.10.x or older (default `True` in 0.11 and 0.12) |
| `NATIVE_API_ENABLED` | `False` | Native routes (`/api/native/v1/`) answer; off: 404 |
| `NATIVE_DEVICE_KEY` | `"optional"` | Bind native sessions to the key the app sends (`required`: refuse sign-ins without one); see [mobile](mobile.md#device-keys) |
| `NATIVE_DEVICE_PROOF_SKEW` | `300` | Seconds a refresh proof's time may differ from the server's |
| `ATTESTATION_MODE` | `"off"` | App attestation of native sign-ins: `off`, `report`, `enforce` ([mobile](mobile.md#app-attestation)) |
| `ATTESTATION_VERIFIERS` | App Attest, Play Integrity | Verifier class per platform |
| `ATTESTATION_CHALLENGE_TTL` | `300` | Seconds an attestation challenge lives |
| `APP_ATTEST_ENVIRONMENT` | `"production"` | App Attest environment of the builds (`development` for debug) |
| `PLAY_INTEGRITY_CREDENTIALS`, `PLAY_INTEGRITY_DEVICE_VERDICTS`, `PLAY_INTEGRITY_MAX_AGE` | `""`, device or strong integrity, `300` | Play Integrity: service account, accepted device verdicts, oldest token |
| `NATIVE_MIN_VERSIONS` | `{}` | Oldest app version served per platform (`{"ios": "2.1"}`); older: 426 `client_update_required` ([mobile](mobile.md#minimum-app-version)) |
| `SESSION_NATIVE_ACCESS_SECONDS` | `900` | Lifetime of a native access token |
| `SESSION_NATIVE_IDLE_SECONDS` | 30 days | A native session unused this long ends |
| `SESSION_NATIVE_MAX_AGE` | 90 days | Absolute maximum age of a native session |
| `RECOVERY_CODES_QUANTITY` | `9` | Default size of a recovery-code list |
| `TOTP_ISSUER` | `""` | Issuer in the app; empty uses `APP_NAME` |
| `WEBAUTHN_RP_ID` | `""` | Empty uses the request host |
| `WEBAUTHN_RP_NAME` | `""` | Empty uses `APP_NAME` |
| `WEBAUTHN_ORIGINS` | `()` | Extra accepted origins (web routes; native routes accept the apps' origins, see [mobile](mobile.md#associated-domains-and-passkeys)) |
| `WEBAUTHN_REQUIRE_UV` | `False` | Demand user verification (biometrics, device PIN) in every passkey ceremony |
| `WEBAUTHN_CHALLENGE_TTL` | `300` | Seconds a challenge stays in the cache |
| `SIGNUP_ENABLED` | `True` | Public signup on/off |
| `EMAIL_VERIFICATION_REQUIRED` | `True` | New accounts confirm the e-mail by code; off answers with a session |
| `MFA_POLICY` | `"always"` | Who must pass a second factor: `always`, `privileged` or `optional` |
| `REGISTRATION_ENABLED` | `False` | Self-service accounts inside a workspace |
| `REGISTRATION_PROFILES` | `{}` | Kinds of account: `{key: {"required": (...), "fields": (...)}}` |
| `REGISTRATION_FIELDS` | `()` | User-model fields accepted for every profile |
| `REGISTRATION_PROFILE_FIELD` | `""` | User-model field that stores the profile key |
| `INVITATION_TTL_SECONDS` | 7 days | Lifetime of an invitation |
| `INVITATION_MODE` | `"link"` | `link`: the e-mail carries a single-use link; `informative`: it only names the central login page (no token) |
| `INVITATION_ACCEPT_URL` | `"{origin}/accept-invitation?token={token}"` | Link in the invitation e-mail (link mode) |
| `INVITATION_ENTRY_URL` | `"{origin}/"` | Central login page named in the e-mail (informative mode); `{origin}` is the public host |
| `INVITATION_FIELDS` | `{}` | Informative mode: user-model fields asked on first access, `{"required": (...), "fields": (...)}` |
| `INVITATION_RETENTION_DAYS` | `90` | Days an accepted, revoked or expired invitation is kept before `purge_personal_data` deletes it |

Throttle scopes (`rest_framework()`): `anon` 100/hour, `user` 1000/hour,
`auth_login` 10/min, `auth_register` 5/min, `auth_otp` 10/min,
`auth_lookup` 60/min, `auth_refresh` 60/min, `auth_sessions` 30/min,
`native_refresh` 600/min (per IP), `native_installation` 60/min (per app
installation, on every native route). Override one with
`rest_framework(DEFAULT_THROTTLE_RATES={"anon": "50/hour"})`.

## E-mail

Templates live in `templates/tripaulx/mail/`: `base.html`, `code_base.*`,
`email_verify.*`, `login_2fa.*`, `password_reset.*`, `invite.*` and
`invite_notice.*` (the informative invitation) (`.html` and `.txt`). A project overrides any of them by creating the same path in its
own `templates/` folder. The context has `app_name` and `logo_url`.

The Mailgun backend reads its configuration from the `MailgunConfig`
singleton (public admin; the API key is encrypted with `core.crypto`). Until
it is enabled with a key and a domain, messages go to the fallback backend.

```python
MAILERS = {
    "default": {
        "BACKEND": "tripaulx.mail.backends.MailgunEmailBackend",
        "OPTIONS": {
            "fallback_backend": "django.core.mail.backends.smtp.EmailBackend",
            "fallback_options": {"host": "smtp.example.com", "port": 587},
            "timeout": 10,
        },
    },
}
```

Every `OPTIONS` key is a keyword argument of the backend; Django rejects
unknown ones.

Tools to check the setup:

- `tripaulx.mail.services.email_available()` tells whether sent e-mail
  reaches anyone: Mailgun ready, an SMTP host, or a local backend (console,
  locmem, file). `GET /api/auth/config/` exposes it as `email_available`.
- `manage.py send_test_mail --to you@example.com [--template invite]
  [--lang pt-br]` sends one of the e-mails with sample data.
- `path("__mail/", include("tripaulx.mail.urls"))` in the public URLconf
  previews an e-mail in the browser at `/__mail/<name>/?lang=pt-br&format=txt`
  (404 unless `DEBUG`).
- A project registers samples for its own e-mails with
  `tripaulx.mail.services.register_sample("monthly_report", lambda: {...})`.

## Personal data

The user's `email`, `first_name`, `last_name`, `display_name`, `birth_date`
and `tax_id` are encrypted at rest, and so are the invitation's e-mail and
name, the trusted device's label, IP and user agent, the session's device
name, IPs and user agent, the passkey's name and the recovery code's label.
The API answers with the same clear values.

- `User.objects.by_email(address)`, `filter(email=...)` and `email__iexact`
  go through `email_index`: the e-mail is unique per schema **without regard
  to case**. Other lookups on these fields (`icontains`, `startswith`) raise
  `FieldError`; sort users in Python, not with `order_by("email")`.
- `tax_id` is stored as letters and digits and is unique per schema through
  `tax_id_index`. A registration profile may accept `display_name`,
  `birth_date` and `tax_id` (`REGISTRATION_FIELDS`); a tax id already used is
  refused. Extra checks: `PII_TAX_ID_VALIDATORS`.
- The admin finds a user by the exact e-mail or tax id, and its history no
  longer stores the e-mail.
- Existing projects: the template's `users/migrations/0002_personal_data.py`
  and `0003_encrypt_personal_data.py`. See [privacy](privacy.md).

## Encrypted fields

`tripaulx.core.crypto.encrypt()` / `decrypt()` use Fernet with
`FIELD_ENCRYPTION_KEY`. `decrypt()` logs and returns `""` when the key is
wrong. The template's `prod.py` calls `validate_field_key()`, so production
does not start without a valid key; `./start` generates one in `.env.local`.

## Tests

`tripaulx.core.testing.TenantAPITestCase` gives `api_client(user=None)` (a
DRF client on the tenant domain with a schema-bound JWT) and
`anon_api_client()`.
