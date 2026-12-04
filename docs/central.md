# Central login and workspace switch

`tripaulx.central` gives people who belong to several workspaces one place to
sign in and a way to go from one workspace to another. It works whether
workspaces are routed by subdomain, by path or both ([routing](routing.md)).

Portuguese version: [pt-BR/central.md](pt-BR/central.md).

## The idea

There is **no global account**. Each workspace keeps its own users and its own
passwords. What ties a person to their workspaces is an e-mail address they
proved they read.

The central side **never issues a token of a workspace**. It hands out a
single-use entry pass, and the workspace itself checks everything again and
issues its own tokens. A flaw in the central login therefore cannot mint a
session of a workspace by itself.

## Wiring

The project template already does this.

```python
# config/urls_public.py (public schema)
(path("api/central/", include("tripaulx.central.api.urls")),)

# config/urls.py (workspaces)
(path("api/auth/", include("tripaulx.central.api.urls_workspace")),)
```

Native apps get the same steps under `/api/native/v1/` (see
[Native apps](#native-apps) and [mobile](mobile.md)):

```python
# config/urls_public.py
(path("api/native/v1/central/", include("tripaulx.central.api.urls_native")),)

# config/urls.py
(path("api/native/v1/auth/", include("tripaulx.central.api.urls_native_workspace")),)
```

`tripaulx.settings.apps` installs the app in the public schema; run
`migrate_schemas`.

## The flow

| Step | Request | Answer |
|---|---|---|
| 1. E-mail | `POST /api/central/start/` `{email}` | `{ticket, expires_in, resend_in}` |
| 2. Code | `POST /api/central/code/` `{ticket, code}` | `{session, expires_in, workspaces}` |
| 3. List | `GET /api/central/workspaces/` | `{workspaces}` |
| 4. Password | `POST /api/central/password/` `{workspace, password}` | `{workspaces}` |
| 4. or passkey | `POST /api/central/passkey/options/` `{workspace}`, then `POST /api/central/passkey/verify/` `{workspace, credential}` | `{options, expires_in}`, then `{workspaces}` |
| 4. or invitation | `POST /api/central/invitations/accept/` `{workspace, full_name, password, password_confirm, ...}` ([informative invitations](#informative-invitations)) | `{workspaces}` |
| 5. Pass | `POST /api/central/enter/` `{workspace}` | `{entry_pass, enter_url, expires_in}` |
| 6. Entry | `POST <enter_url>` `{entry_pass}` | the tokens of that workspace |
| Sign out | `POST /api/central/forget/` | 204 |

Steps 3 to 5 and the sign-out send the `session` of step 2 in the
`X-Central-Session` header. A workspace in the list is
`{id, name, url, unlocked, passkey, role}`; `id` is its public id, `passkey`
says whether it can be unlocked with a passkey from this page
([below](#passkey-instead-of-the-password)) and `role` is the role of the
account there (`owner`, `admin` or `member`).

Switching workspace is steps 5 and 6 again. Step 4 is only needed for a
workspace that is not `unlocked`: step 5 then answers 403 with
`password_required`.

## The rules

1. The central endpoints only exist on the public schema; redeeming only
   exists inside a workspace.
2. A pass is 256 random bits. Only its hash is stored, in a table of the
   public schema, and it lasts 60 seconds.
3. A pass is burned by a conditional `UPDATE` **before** any other check, so it
   is single use even when the rest fails.
4. A pass is for one workspace: its target must be the schema the request was
   routed to.
5. A pass carries the user id of that schema **and** the e-mail; both must
   match an active account.
6. The account's current e-mail must be proven in that workspace. Changing the
   e-mail makes the proof stale.
7. When the request carries an `Origin`, it must be one of the public hostnames
   or `CENTRAL_ORIGINS`.
8. A workspace is listed only where the account proved the e-mail: a code sent
   by e-mail was typed there, or an invitation was accepted. Being registered
   with an address is not enough, because whoever manages a workspace can
   create an account with anyone's e-mail.
9. The list is checked again on every read: the workspace exists and is
   active, the account is active, its e-mail still is the proven one.
10. A workspace stays unlocked while the central session lives (12 hours), the
    account is active with the same e-mail, and its password did not change
    (or, unlocked with a passkey, the account still holds that passkey).
11. Wrong passwords and failed passkeys are counted together by e-mail: five
    in fifteen minutes lock the step, even for the right password or passkey.
12. Signing out deletes the central session and everything it unlocked.
13. The tokens issued on entry are bound to the workspace schema, like every
    other token of the SDK.
14. The e-mail step answers the same for every address. Whether the e-mail
    goes out to an address with no workspace is capped by
    `CENTRAL_UNKNOWN_SENDS_PER_HOUR`.

Two more, about stronger accounts:

- An account with an authenticator app that unlocked the workspace with its
  password is still asked for its code: step 6 answers the usual
  `mfa_required` challenge and the login ends at `login/verify/`. Unlocked
  with a passkey, it is not asked: the passkey is the strong factor, as in the
  workspace's own passkey login.
- A passkey-only account cannot be unlocked with a password; it unlocks with
  its passkey.

## One password for several workspaces

Unlocking checks the password inside the chosen workspace only. Accounts of
the same e-mail in other workspaces are unlocked together **only when they
hold the very same password record** (same salt and hash), which happens when
the record was copied from one account to the other. Typing the same password
twice in two workspaces creates two different records, and each is asked once.

## Passkey instead of the password

A workspace can also be unlocked with a passkey of the account in it. There
is no central passkey: passkeys stay on the account, inside the workspace
schema, as the workspace registered them
([accounts](accounts.md)). The central login only runs the ceremony against
them.

1. `POST /api/central/passkey/options/` `{workspace}` answers
   `{options, expires_in}`. Hand `options` to `navigator.credentials.get`.
2. `POST /api/central/passkey/verify/` `{workspace, credential}` with the
   result answers the updated `{workspaces}`. Then step 5 as usual.

The rules:

- **Which passkeys.** The assertion is checked inside the workspace schema,
  against the passkeys of the accounts the list shows for the proven e-mail
  there, and nothing else. A passkey of another account, or of the same
  person in another workspace, is refused.
- **Which RP ID.** The one the workspace's passkeys were made for: the host of
  the workspace address, or `WEBAUTHN_RP_ID` when the project pins it. The
  browser only uses it when the host of the page is that RP ID or a subdomain
  of it. The server cannot see the page: it decides `passkey` from the host of
  the central API request, and checks the origin against that host plus
  `WEBAUTHN_ORIGINS`. So:
  - path mode: every workspace shares the hostname, so one RP ID. Nothing to
    configure when the front end is served from the API host;
  - subdomain mode: pin `WEBAUTHN_RP_ID` to the parent domain (e.g.
    `example.com`) **before** people register passkeys; without it a
    workspace's passkeys belong to its own subdomain and `passkey` is false.
    Pinning it later invalidates every passkey already registered, in the
    workspace's own passkey login too: passkey-only accounts must turn password
    login back on first, and people re-register;
  - a front end on another origin (one listed in `CENTRAL_ORIGINS`): list that
    origin in `WEBAUTHN_ORIGINS` (`APP_WEBAUTHN_ORIGINS`) too, and serve it
    from a host under the RP ID. Otherwise `passkey` may be true while the
    browser refuses the RP ID or the origin check fails, and each failure
    counts toward the lockout;
  - both modes: a workspace addressed by path works like path mode; one with
    its own domain needs the pinned RP ID to cover that domain.
- **The challenge** is kept on the server, under the central session and the
  workspace, for `WEBAUTHN_CHALLENGE_TTL` seconds (300). It is removed before
  the assertion is checked: single use, even when the check fails. A new
  `options/` replaces it. Like the other WebAuthn challenges, it needs a
  cache shared by every process.
- **Failures.** A failed assertion, a missing or used challenge and an
  unknown workspace all answer the same 401 and count toward the lockout of
  rule 11, together with wrong passwords. The throttle scope is
  `central_passkey`.
- **What it unlocks.** That workspace only. A passkey never unlocks the other
  workspaces, even those that hold the same password record.
- **When it locks again.** When the session ends, the account is deactivated
  or its e-mail changes, and when that passkey is removed. A new password does
  not lock it: the password was not used.
- **The pass.** It records that a passkey unlocked the workspace, and which
  one. Redeeming it checks that the account still holds that passkey; the
  password rules (not passkey-only) do not apply to it.
- **Nothing before the e-mail.** Both endpoints need the central session, so
  nobody learns whether an account has a passkey before proving the e-mail. A
  workspace that is not listed answers like one without passkeys.

## Informative invitations

With `INVITATION_MODE = "informative"` ([accounts](accounts.md#informative-invitations))
the invitation e-mail opens nothing: it names this login page. The invited
person types the address, proves it with the code, and finds the invitation
in the list:

```json
{"id": "<uuid>", "name": "Acme", "url": "...", "unlocked": false,
 "passkey": false, "role": "admin",
 "invitation": {"expires_at": "2027-01-08T12:00:00Z", "full_name": "Ana Souza"}}
```

`role` is the invited role and `invitation.full_name` the name typed by
whoever invited (a prefill). Choosing it asks for the full name (required),
a new password twice and the fields of `invitation_fields` (from
`GET /api/auth/config/`), sent at the top level of the body:

```
POST /api/central/invitations/accept/
X-Central-Session: <session>
{"workspace": "<uuid>", "full_name": "Ana Souza", "password": "...",
 "password_confirm": "...", "tax_id": "...", "display_name": "Ana"}
```

The account is created inside the workspace with a verified e-mail (the code
proved the mailbox) and the invited role, the invitation is claimed in the
same transaction, the proof is recorded (`email_proven`,
`via="central_invitation"`), and the answer is the list again, with the
workspace now a normal, `unlocked` entry: step 5 (`enter/`) issues its pass.

How the list finds invitations: they live in each workspace schema, encrypted
and indexed with the workspace's key and pepper, while the central session
only knows the **global** blind index of the e-mail. A public table,
`PendingInvitation`, keeps that global index with the workspace schema, the
invitation id and the expiry. It is written and removed in the same
transaction that creates, replaces, revokes or accepts the invitation
(signals `invitation_issued` and `invitation_closed`), and only in
informative mode. It is a hint: every listing checks again inside the schema
that the invitation is still pending, that its e-mail still is the session's,
that the e-mail has no account there yet (a member keeps the normal entry)
and that the workspace is active and its schema exists. Anything else lists
nothing. Expired rows, inactive workspaces and workspaces already listed are
left out by the query, `CENTRAL_MAX_WORKSPACES` caps the entries that passed
the checks, and the rows read are bounded (four times that cap), so stale or
flooded rows cannot push a real invitation off the list. An invited address
also counts as known in step 1, so it gets its
code even with `CENTRAL_UNKNOWN_SENDS_PER_HOUR = 0`.

Rules of the step:

- It needs the central session (header or cookie, like steps 3 to 5) and
  answers 404 in link mode.
- The session must have been opened by a **code typed for it**. A session a
  [trusted browser](#trusted-browser) opened (no code) may list invitations
  but answers 403 `code_required` here: the inbox is proven by a code, never
  by the device alone. The client starts again with
  `start/` `{email, require_code: true}`, which ignores the device token (body
  or cookie) and always sends a code. Sessions opened before this column
  existed count as device sessions.
- It shares the lockout of the password: refused with `locked` while locked,
  and a workspace with no invitation for the e-mail counts as a failed
  unlock, and so does a unique value (the tax id) another account holds (the
  answer stays the one registration gives). A weak password or a missing
  field does not count.
- Throttle scope `central_password`.
- A second acceptance, or an invitation revoked, replaced or expired after
  the list was read, answers 400 `invitation_invalid`. Two acceptances at the
  same moment create one account.
- Password rules are the workspace's (`password_rejected`, `field`); fields
  are validated by the user model (`invalid`, `field`); anything not in
  `INVITATION_FIELDS` is ignored, so the role or staff flags cannot be sent.

## Proofs

`tripaulx.accounts` sends the `email_proven` signal when an e-mailed code is
typed (verification, login code, password reset) and when an invitation is
accepted (by its link, or in the central login after the code:
`via="central_invitation"`). `tripaulx.central` stores it as an `EmailProof` row. An account
created by an administrator has no proof until its owner types a code. The one
exception is `create_workspace_admin --email-proven` (which `./start` passes):
the operator of the server vouches for the e-mail and the proof is recorded
with `via="operator"`.

## Options

All in `TRIPAULX`, with the defaults in `tripaulx/central/conf.py`:
`CENTRAL_LOGIN_ENABLED`, `CENTRAL_CODE_*`, `CENTRAL_CODES_PER_EMAIL_PER_HOUR`,
`CENTRAL_STARTS_PER_IP_PER_HOUR`, `CENTRAL_UNKNOWN_SENDS_PER_HOUR`,
`CENTRAL_SESSION_SECONDS`, `CENTRAL_PASSWORD_MAX_FAILURES`,
`CENTRAL_PASSWORD_WINDOW_SECONDS`, `CENTRAL_PASS_TTL_SECONDS`,
`CENTRAL_ENTER_PATH`, `CENTRAL_NATIVE_ENTER_PATH` (where a native app redeems
its pass, default `/api/native/v1/auth/enter/`), `CENTRAL_ORIGINS`,
`CENTRAL_PASS_BIND_COOKIE_NAME`,
`CENTRAL_MAX_WORKSPACES` and
`CENTRAL_RETENTION_DAYS` (days an expired session or trusted browser is kept
before it is deleted; 0, the default, deletes it at expiry). The
passkey step also reads `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGINS` and
`WEBAUTHN_CHALLENGE_TTL` of `tripaulx.accounts`.

The limits use the cache, like the API throttles: production needs a cache
shared by every process.

## Trusted browser

`code/` accepts `trust_device: true` and then also answers with
`device_token` and `device_token_max_age` (30 days). Sending that token in
`start/` (`{email, device_token}`) skips the code: the answer already is the
central session, with `trusted_device: true` (`require_code: true` ignores
the token and sends a code anyway). It replaces the **code only**: a
new session starts with every workspace locked, so the password (or a
passkey) is still asked. The token is tied to one e-mail and only its hash is stored.
`POST /api/central/devices/forget/` `{device_token}` stops trusting the
browser. `CENTRAL_TRUSTED_DEVICES` turns the feature off.

With `CENTRAL_SESSION_COOKIE` on, the token never travels in a body: `code/`
sets it in its own `HttpOnly`, `SameSite=Strict` cookie
(`CENTRAL_DEVICE_COOKIE_NAME`, default `tpsdk_central_device`, path of the
central API, `max_age` = `CENTRAL_DEVICE_MAX_AGE`), and `start/` and
`devices/forget/` read it from there (only from a trusted origin). The answer
of `code/` still carries `device_token_max_age`. `devices/forget/` with an
empty body forgets the browser of the cookie and clears it.

## Errors

Every refusal answers `{detail, code, ...}`: `detail` is the translated
message for people, `code` is stable and is what clients branch on.

| Code | Status | When |
|---|---|---|
| `invalid_code` | 400 | wrong, expired or unknown code or ticket |
| `code_locked` | 429 | too many wrong codes: ask for a new one |
| `too_many_codes` | 429 | too many codes for the address or the IP this hour |
| `session_expired` | 401 | no central session, or it ended: start over |
| `invalid_password` | 401 | wrong password, or a workspace that is not listed |
| `passkey_failed` | 401 | the passkey assertion failed (same rules as above) |
| `passkey_unavailable` | 400 | the workspace cannot be unlocked with a passkey here |
| `locked` | 429 | five failed unlocks: wait |
| `password_required` | 403 | the workspace is not unlocked (step 5) |
| `code_required` | 403 | accepting an invitation in a session a trusted browser opened: start again with `require_code` |
| `invitation_invalid` | 400 | the invitation is gone (accepted, revoked, replaced, expired) or not for this e-mail |
| `password_rejected` | 400 | the new password of an invitation breaks a rule (`field`) |
| `pass_refused` | 401 | the pass cannot be redeemed (step 6) |

`locked` and `too_many_codes` also carry `retry_after` (seconds), sent again
in the `Retry-After` header: the time until the lockout window or the hourly
window ends. The throttles of DRF answer 429 with `code: "throttled"`,
`retry_after` and `Retry-After`; every other error has a `code` too (see
[accounts](accounts.md#errors)). The boolean flags of older releases (`password_required: true`,
`passkey_unavailable: true`) are still sent.

## Session in a cookie

With `CENTRAL_SESSION_COOKIE` on, the session token is not in the body: it
goes in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie limited to the
central endpoints, and the next steps read it from there (the header still
works). The same origin rule of the refresh cookie applies
([accounts](accounts.md#refresh-token-in-a-cookie)). Together with
`REFRESH_COOKIE`, a browser front end never holds a long-lived token in
script-readable storage.

### The pass is bound to the browser

`HttpOnly` keeps a script from copying a stored token, not from asking for a
new one: a script injected in the central page could mint a pass and redeem it
from another machine, getting a fresh refresh token there. So in cookie mode
(`CENTRAL_SESSION_COOKIE` or `REFRESH_COOKIE` on) `enter/` and `staff/enter/`
also set a random nonce in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie
(`CENTRAL_PASS_BIND_COOKIE_NAME`, default `tpsdk_pass_bind`, path `/`,
`max_age` = `CENTRAL_SESSION_SECONDS`), and the pass keeps its SHA-256. The
cookie's domain is `BASE_DOMAIN` when workspaces have subdomains (`subdomain`
and `both` modes) and the central host itself when they are routed by path, so
the browser sends it to the workspace. Redeeming burns the pass first, then
refuses it (`pass_refused`, logged as `unbound`) without the same cookie. The
cookie value carries a MAC that ties it to the central session (or the staff
account) that asked, so the server only reuses a value it issued to that same
session: a script cannot plant a value it knows. Once the browser holds the
cookie, its nonce serves every later pass, parallel ones included. The very
first passes of a browser must not be asked in parallel: each would mint its
own nonce, the last `Set-Cookie` wins, and the other passes are refused
(`unbound`) and burned. The web kit asks one pass at a time and needs nothing
else (its requests already carry cookies).

Not bound, and redeemed as before: body mode (the script reads the session
token anyway); a workspace the cookie cannot reach (a custom domain, a central
host outside `BASE_DOMAIN` or a single-label base domain such as `localhost`,
or, by path, a workspace on another hostname); passes minted before the
upgrade. The workspace and the central host must be same-site (they are, by
subdomain and by path), or `SameSite=Strict` keeps the cookie away.

## Native apps

`/api/native/v1/central/` serves `start/`, `code/`, `workspaces/`, `password/`,
`passkey/options/`, `passkey/verify/`, `invitations/accept/`, `enter/`, `forget/` and `devices/forget/` to native apps, on the public hosts,
with the rules of every native route ([mobile](mobile.md)): no cookie in or
out, browsers refused (403 `browser_not_allowed`), `X-Installation-Id`
required, 404 while `NATIVE_API_ENABLED` is off.

- The central session travels in the body and comes back in
  `X-Central-Session` only; the trusted-device token in the body only.
- Each central session, trusted device and entry pass records its client:
  `client_kind` (`web`, `ios`, `android`, `unknown`) and, for an app,
  `installation` (the blind index of its installation id, platform scope).
  Each one only works for that client: a web session or device on a native
  route (or the reverse), or one of another installation, answers like an
  unknown one (`session_expired`, a code asked again).
- `enter/` answers `enter_url` = `<workspace>` + `CENTRAL_NATIVE_ENTER_PATH`.
  The pass is bound to the installation, not to a cookie: only that
  installation redeems it, at the native route. A web pass at the native
  route, a native pass at the web route, or a pass of another installation
  is burned and refused (`pass_refused`, logged as `wrong_client`).
- The redemption answers a native session (tokens in the body and their
  lifetimes), or the `mfa_required` challenge to finish at
  `/api/native/v1/auth/login/verify/`.
- Unlocking with a passkey needs the apps in `MOBILE_APPS`: the RP ID is the
  workspace's (or `WEBAUTHN_RP_ID`) whatever the host of the request, and only
  the origins the apps sign are accepted ([mobile](mobile.md#associated-domains-and-passkeys)).
  Without them `passkey` is `false` and the options answer `passkey_unavailable`.
- Not native yet: platform staff entry.

Rows from before this release are `web` with no installation, so browsers keep
working.

## Admin

Proofs, sessions, trusted browsers and passes are listed in the Django admin
of the **public schema only**, read-only. Deleting a row revokes it. They never
show up in the admin of a workspace, since the tables hold every workspace's
rows.

## Personal data

These tables never store the address: only its **global blind index**
(`email_index`, under `APP_PII_INDEX_PEPPER`), which is all the limits, the
code HMAC and the directory need. The account's e-mail is decrypted inside its
own workspace and compared with that index. IPs, user agents and the staff
actor of a pass are encrypted with the platform key. Of a native app, only
the blind index of its installation id (`installation`, platform scope) is
kept, never the id. The admin finds a row by the exact address.

- After the global pepper changes, run `reindex_personal_data --global` right
  after the deploy: proofs are matched by the current index only, and the
  command rebuilds them from the account they point at. Pending invitations
  are rebuilt the same way, from the pending invitations of every workspace;
  a schema missing from the database is skipped, and one that fails is logged
  (schema name and error class only) and skipped without stopping the rest.
- `purge_personal_data` deletes expired codes, passes, sessions and trusted
  browsers (`CENTRAL_RETENTION_DAYS`), and the invitation hints whose
  invitation expired.
- The service functions take the index, not the address:
  `directory.proven_workspaces(index)`, `sessions.open_session(request, index)`,
  `devices.trust(request, index)` (`central.services.emails.email_index`).

See [privacy](privacy.md).

## Platform staff entering a workspace

The platform holds no master key. To help a customer, a member of the
platform staff enters **the support account of that workspace**: an ordinary
member of it, with the e-mail in `CENTRAL_SUPPORT_EMAIL` and no password.
`CENTRAL_SUPPORT_AUTOCREATE` creates it in every new workspace;
`tripaulx.central.services.support.ensure_account` creates it in existing ones.

| Step | Request (public schema, staff JWT) | Answer |
|---|---|---|
| List | `GET /api/central/staff/workspaces/` | `{workspaces: [{id, name, can_enter}]}` |
| Pass | `POST /api/central/staff/enter/` `{workspace}` | `{entry_pass, enter_url, expires_in}` |

- Only an active `is_staff` user of the public schema may ask.
- Asking and entering are both written to the workspace's audit trail, with
  who asked.
- The pass is redeemed at the usual `api/auth/enter/`. The answer is one
  access token, with the staff member's e-mail in the `staff_actor` claim, and
  **no refresh token**: the session ends when the access token does. It is an
  `AuthSession` (method `support`) like any other: deactivating the support
  account (or the admin's "Revoke" action) stops its access token at once.
- The kind of pass is read from the database: a member pass can never become a
  staff pass.
- Whoever asked must still be staff when the pass is redeemed.
- The workspace is in control: deactivating its support account closes the
  door, and an account it deactivated is never turned back on by the SDK.
