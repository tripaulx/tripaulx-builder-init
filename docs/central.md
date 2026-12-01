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

`tripaulx.settings.apps` installs the app in the public schema; run
`migrate_schemas`.

## The flow

| Step | Request | Answer |
|---|---|---|
| 1. E-mail | `POST /api/central/start/` `{email}` | `{ticket, expires_in, resend_in}` |
| 2. Code | `POST /api/central/code/` `{ticket, code}` | `{session, expires_in, workspaces}` |
| 3. List | `GET /api/central/workspaces/` | `{workspaces}` |
| 4. Password | `POST /api/central/password/` `{workspace, password}` | `{workspaces}` |
| 5. Pass | `POST /api/central/enter/` `{workspace}` | `{entry_pass, enter_url, expires_in}` |
| 6. Entry | `POST <enter_url>` `{entry_pass}` | the tokens of that workspace |
| Sign out | `POST /api/central/forget/` | 204 |

Steps 3 to 5 and the sign-out send the `session` of step 2 in the
`X-Central-Session` header. A workspace in the list is
`{id, name, url, unlocked}`; `id` is its public id.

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
    account is active with the same e-mail, and its password did not change.
11. Wrong passwords are counted by e-mail: five in fifteen minutes lock the
    step, even for the right password.
12. Signing out deletes the central session and everything it unlocked.
13. The tokens issued on entry are bound to the workspace schema, like every
    other token of the SDK.
14. The e-mail step answers the same for every address. Whether the e-mail
    goes out to an address with no workspace is capped by
    `CENTRAL_UNKNOWN_SENDS_PER_HOUR`.

Two more, about stronger accounts:

- An account with an authenticator app is still asked for its code: step 6
  answers the usual `mfa_required` challenge and the login ends at
  `login/verify/`.
- A passkey-only account cannot be unlocked with a password.

## One password for several workspaces

Unlocking checks the password inside the chosen workspace only. Accounts of
the same e-mail in other workspaces are unlocked together **only when they
hold the very same password record** (same salt and hash), which happens when
the record was copied from one account to the other. Typing the same password
twice in two workspaces creates two different records, and each is asked once.

## Proofs

`tripaulx.accounts` sends the `email_proven` signal when an e-mailed code is
typed (verification, login code, password reset) and when an invitation is
accepted. `tripaulx.central` stores it as an `EmailProof` row. An account
created by an administrator has no proof until its owner types a code.

## Options

All in `TRIPAULX`, with the defaults in `tripaulx/central/conf.py`:
`CENTRAL_LOGIN_ENABLED`, `CENTRAL_CODE_*`, `CENTRAL_CODES_PER_EMAIL_PER_HOUR`,
`CENTRAL_STARTS_PER_IP_PER_HOUR`, `CENTRAL_UNKNOWN_SENDS_PER_HOUR`,
`CENTRAL_SESSION_SECONDS`, `CENTRAL_PASSWORD_MAX_FAILURES`,
`CENTRAL_PASSWORD_WINDOW_SECONDS`, `CENTRAL_PASS_TTL_SECONDS`,
`CENTRAL_ENTER_PATH`, `CENTRAL_ORIGINS` and `CENTRAL_MAX_WORKSPACES`.

The limits use the cache, like the API throttles: production needs a cache
shared by every process.

## Trusted browser

`code/` accepts `trust_device: true` and then also answers with
`device_token` and `device_token_max_age` (30 days). Sending that token in
`start/` (`{email, device_token}`) skips the code: the answer already is the
central session, with `trusted_device: true`. It replaces the **code only**: a
new session starts with every workspace locked, so the password is still
asked. The token is tied to one e-mail and only its hash is stored.
`POST /api/central/devices/forget/` `{device_token}` stops trusting the
browser. `CENTRAL_TRUSTED_DEVICES` turns the feature off.

## Session in a cookie

With `CENTRAL_SESSION_COOKIE` on, the session token is not in the body: it
goes in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie limited to the
central endpoints, and the next steps read it from there (the header still
works). The same origin rule of the refresh cookie applies
([accounts](accounts.md#refresh-token-in-a-cookie)). Together with
`REFRESH_COOKIE`, a browser front end never holds a long-lived token in
script-readable storage.

## Admin

Proofs, sessions, trusted browsers and passes are listed in the Django admin
of the **public schema only**, read-only. Deleting a row revokes it. They never
show up in the admin of a workspace, since the tables hold every workspace's
rows.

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
  **no refresh token**: the session ends when the access token does.
- The kind of pass is read from the database: a member pass can never become a
  staff pass.
- Whoever asked must still be staff when the pass is redeemed.
- The workspace is in control: deactivating its support account closes the
  door, and an account it deactivated is never turned back on by the SDK.

## Not here yet

- A passkey at the central login.
