# Changelog

All notable changes to **tripaulx-sdk** and the project template are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.10.0] - 2026-12-02

Personal data encrypted at rest (design: `docs/design/pii-encryption.md`, guide:
`docs/privacy.md`). E-mails, names, tax ids, birth dates, IPs, user agents and typed
text are encrypted with the vault (the workspace key, or the `@platform` key in the
public schema) and found through blind indexes; the central login keeps only a global
index of the address. API shapes do not change. **Not additive:** a new secret is
required in production, data migrations rewrite existing rows, and some queries on
personal fields stop working.

### Upgrade (projects)

1. **New secret, before the deploy.** Generate `APP_PII_INDEX_PEPPER` with
   `manage.py generate_pii_pepper` and set it on the web and the worker app. The
   template's `prod.py` refuses to start without it (`validate_index_pepper`), and the
   migrations compute the global indexes with it: setting it later would leave rows
   indexed under the development fallback. Keep it in a password manager, like
   `APP_VAULT_MASTER_KEY`. Optional: `APP_PII_PREVIOUS_INDEX_PEPPERS` (rotation) and
   `APP_PII_TAX_ID_VALIDATORS`. Template files: `.env.example`, `.env.prod.example`,
   `config/settings/base_parts/tripaulx.py`, `config/settings/prod.py`, `Dockerfile`
   (build-time dummy pepper), `entrypoint.sh`, `start`, `CLAUDE.md`,
   `docs/deployment.md`. `manage.py check --deploy` reports a missing or malformed
   pepper as `tripaulx.E002`, also in projects that keep their own `prod.py`.
2. **Your code first.** Lookups other than `exact`, `iexact`, `in` and `isnull` on a
   personal field raise `FieldError` (`email__icontains`, `startswith`...);
   `order_by("email")` or `order_by("first_name")` sorts ciphertexts (sort in Python);
   raw SQL, BI tools and `QuerySet.update()` of these columns see or write ciphertexts
   (an `update()` of a source must also set its index). Check the user model, the
   invitations, the audit `detail` (`detail__x` raises), the AI events and the
   backlog. Central services now take an e-mail index: `directory.proven_workspaces`,
   `find`, `has_workspace`, `sessions.open_session`, `devices.trust`
   (`central.services.emails.email_index`); `CentralDevice.find` takes a list of
   candidate indexes.
3. **User migrations.** Copy `template/users/migrations/0002_personal_data.py`
   (schema: encrypted text columns, new fields and indexes) and
   `0003_encrypt_personal_data.py` (data) into `users/migrations/`; if the project
   already has a `0002`, rename them after its latest migration and fix their
   `dependencies`.
4. **`migrate_schemas`** (shared, then every schema). The SDK data migrations
   (`tpsdk_central 0006`, `tpsdk_tenants 0005`, `tpsdk_partners 0003`,
   `tpsdk_accounts 0004`, `tpsdk_backlog 0003`, `tpsdk_ai 0003`, all
   `encrypt_personal_data`) and the user one encrypt existing rows in batches of 500,
   one transaction per batch (`atomic = False`): they resume where they stopped and
   running them twice changes nothing. Two users of one schema whose e-mails differ
   only by case (or two active seats of one client, or two outside notice addresses)
   stop the migration before anything is written, with the ids of the rows: merge
   them, then migrate again. The template's entrypoint then runs
   `encrypt_personal_data --pending` for rows the previous release wrote during a
   rolling deploy.
5. **Check:** `manage.py encrypt_personal_data --check` reports nothing left.
6. **Schedule** `manage.py purge_personal_data` daily (see `docs/deployment.md`).
7. **Backups** taken before the upgrade still hold clear values: expire them.

**Irreversible part:** the central tables (`CentralCode`, `CentralSession`,
`CentralDevice`, `EmailProof`, `EntryPass`) keep only the index of the e-mail; the
address is emptied and the reverse migration cannot bring it back (the column is kept,
not dropped). Codes in flight when the deploy happens stop matching (their HMAC now
takes the index): people ask for a new one. Every other data migration is reversible
(it writes the clear values back before the reverse schema migration runs).

### Added
- `tripaulx.vault.pii`: the primitives for personal data.
  - `normalize`: `normalize_email` (NFKC, trimmed, case folded; the domain as mail is delivered to it, IDNA, so a soft hyphen or a zero-width space does not make a second account), `email_domain`, `normalize_name`, `normalize_tax_id` (letters and digits, upper case). `tripaulx.central.services.emails.normalize_email` delegates here.
  - `peppers`: the global index pepper of the public schema, `PII_INDEX_PEPPER` (32 bytes, url-safe base64; empty derives one from `SECRET_KEY`, development only) and `PII_PREVIOUS_INDEX_PEPPERS` for rotation; `validate_index_pepper(current, previous)` for production settings (a malformed previous pepper, or one equal to the current, stops the start); `manage.py generate_pii_pepper`.
  - `scope`: workspace data uses the workspace key and pepper of the vault; public data uses the `@platform` vault key and the global pepper (`scope="auto"`), or always (`scope="platform"`).
  - `index(value, purpose, scope)`: `HMAC-SHA256(pepper, purpose ‖ 0x1F ‖ normalized)`; `candidates(...)` also tries the previous global peppers.
  - Fields (`tripaulx.vault.pii.fields`): `PersonalTextField`, `PersonalEmailField`, `PersonalDateField`, `PersonalJSONField` (encrypted on save, clear on read; a legacy clear value is read as is). Each ciphertext is bound to its table and column (vault format `tv2`): copied to another column, table or workspace it does not decrypt, and a `tv1` value (a secret of `EncryptedTextField`) is refused there. Saving always encrypts, even a value that looks like a ciphertext. `BlindIndexField(source=, purpose=, scope=, keep_without_source=)` (computed in `pre_save`; a database default `""`, so the previous release keeps inserting during a rolling deploy). `exact`, `iexact` and `in` on a personal field with `index=` compare on the index column; other lookups raise `FieldError`; `__is_clear=True` finds values not yet encrypted.
  - `validators`: `validate_tax_id` (3 to 32 letters or digits, then the callables of `PII_TAX_ID_VALIDATORS`), `br_cpf` (off by default), `validate_birth_date`.
  - `admin.PersonalDataAdminMixin`: exact search through the index (`pii_search`), personal columns not sortable, admin history written as `"<verbose name> #<pk>"`.
  - `migration_ops.encrypt_model` / `decrypt_model` for `RunPython`: batches, idempotent, unique-index conflicts reported by ids only, reversible.
- User: `display_name`, `birth_date`, `tax_id` (normalized to letters and digits, unique per schema through `tax_id_index`); registration profiles may accept them (`REGISTRATION_FIELDS`), and a tax id already used is refused (registration and `validate_unique`, so the admin form too). `display_name` and `tax_id` have a database default.
- `User.objects.by_email(email)` and `User.objects.value_taken(name, value, exclude_pk)`.
- `tripaulx.vault.services.cipher`: `encrypt`/`decrypt` take an optional `context`, which writes and requires the `tv2` format (associated data `schema|context`); `is_bound`; `is_ciphertext` checks the whole shape (prefix, version, base64url body), not only the prefix.
- `tripaulx.core.logs.exceptions.describe`: an exception as class path and stack frames, without its message.
- `tripaulx.vault.pii.fields.PersonalIPField`: an IP address encrypted at rest, validated and normalized (no mask, IPv6 compressed); a legacy `inet` text value is read without its `/32`.
- `tripaulx.vault.pii.network`: `clean_ip`, `client_ip` (a forged `X-Forwarded-For` is no address) and `ip_key` (a short global blind index of an address, for cache keys).
- `tripaulx.core.throttling`: `AnonRateThrottle`, `UserRateThrottle` and `ScopedRateThrottle` keyed by the hashed IP; `settings.rest` uses them by default and every SDK view uses them. A client is keyed by one address: DRF's `NUM_PROXIES` (now 1 in `rest_framework()`, CapRover's nginx), or the last valid hop of the `X-Forwarded-For` chain, else `REMOTE_ADDR`.
- `PersonalDataAdminMixin.pii_index_search`: exact search on tables that keep an index only.
- `migration_ops.strip_ip_masks` for the `GenericIPAddressField` to text migrations.
- SDK migrations: `tpsdk_central 0005`, `tpsdk_tenants 0004`, `tpsdk_partners 0002`, `tpsdk_accounts 0003`, `tpsdk_backlog 0002`, `tpsdk_ai 0002` (all `personal_data`; schema only, values kept, nothing dropped).
- Data migrations `encrypt_personal_data`: `tpsdk_central 0006`, `tpsdk_tenants 0005`, `tpsdk_partners 0003`, `tpsdk_accounts 0004`, `tpsdk_backlog 0003`, `tpsdk_ai 0003`; template `users 0003`.
- `tripaulx.vault.pii.migration_ops` (now a package): `index_only_model` (copy a clear e-mail into its global index, then empty it), `reencrypt_rows`, `reindex_rows`, `count_pending`; the unique check also covers multi-column unique constraints with a condition (one active seat per client).
- `tripaulx.vault.services.personal_data`: backfill, check, re-encrypt, reindex and purge, schema by schema. Apps declare index-only columns, retention rules and extra reindex steps in a `personal_data.py` module (`IndexOnly`, `Purge`, `Reindex`); models with personal fields are found by their fields, the project's own included.
- `manage.py encrypt_personal_data [--pending | --check | --reencrypt] [--schema …]`: encrypt what is left in clear (and redact old admin history), report it (fails if anything is left), or rewrite every value under the active key version after `rotate_workspace_key` (`--schema @platform` is the public schema, whose vault key is `@platform`).
- `manage.py reindex_personal_data [--global] [--schema …]`: recompute blind indexes after a pepper change; e-mail proofs are rebuilt from the account they point at.
- `manage.py purge_personal_data [--dry-run] [--schema …]` and the task `tripaulx.vault.tasks.purge.purge_personal_data`: retention of personal data. New settings: `CENTRAL_RETENTION_DAYS` (0: expired central sessions and trusted browsers go at expiry, as before), `TRUSTED_DEVICE_RETENTION_DAYS` (30), `INVITATION_RETENTION_DAYS` (90), `BACKLOG_PENDING_NOTICE_RETENTION_DAYS` (30), `AUDIT_IP_RETENTION_DAYS` (180: the IP of an audit event is emptied, the event stays), `AUDIT_ACTOR_RETENTION_DAYS` (0, keep: the actor e-mail and detail are emptied, the actor's index stays, and `--check` and reindex leave it), `AI_TASK_RESULT_RETENTION_HOURS` (24: finished agent runs of the database task queue are deleted). AI content keeps its per-workspace retention.
- Template: `APP_PII_INDEX_PEPPER`, `APP_PII_PREVIOUS_INDEX_PEPPERS`, `APP_PII_TAX_ID_VALIDATORS`; `prod.py` validates the pepper and the previous ones; `REST_FRAMEWORK = rest_framework(NUM_PROXIES=1)`; gunicorn's access log has no client address, user agent, referer or query string (`--access-logformat`); `./start setup` generates it (also into an existing `.env.local`) and runs `encrypt_personal_data --pending`; the entrypoint runs it after `migrate_schemas`; the deployment guide adds the pepper and a daily `purge_personal_data`.
- Guide: [docs/privacy.md](docs/privacy.md) (+ pt-BR), with notes in `accounts`, `central`, `partners` and `vault`.

### Changed
- **User personal data is encrypted** (`email`, `first_name`, `last_name`, and the new fields). The e-mail is unique per schema **case-insensitively** through `email_index`. Lookups by e-mail go through the index; `email__icontains`, `startswith`, ordering by e-mail or name in the database, raw SQL and BI tools on these columns no longer work (`FieldError` for lookups).
- Member list (`/api/workspace/members/`), the backlog people picker and the partner owner list are sorted in memory (case-insensitive), with the same order as before for ASCII.
- `TripaulxUserAdmin`: ordered by join date; search finds a user by the exact e-mail or tax id; the e-mail column is not sortable; the history no longer stores the e-mail.
- Admin of the security records (codes, passkeys, devices): `user__email` is searched by the exact address.
- Serializers of the user declare `email` as `EmailField` (the OpenAPI schema keeps `format: email`).
- **Central login** (public schema): `CentralCode`, `CentralSession`, `CentralDevice`, `EmailProof` and `EntryPass` keep the **global blind index** of the e-mail (`email_index`, global pepper) and no longer write the address (`email` is emptied by the data migration, not dropped). The code HMAC takes the index. `directory.proven_workspaces`/`find`/`has_workspace`, `sessions.open_session` and `devices.trust` take the index (`central.services.emails.email_index`). IPs and user agents are encrypted with the platform key. `EntryPass.actor_email` (staff) is encrypted with `actor_email_index`. The admin finds rows by the exact address.
- **Audit trail** (`WorkspaceEvent`): `actor_email` (with `actor_email_index`), `detail` and `ip_address` encrypted with the platform key. `detail__…` queries no longer work (read it in Python); filtering by `actor_email` goes through the index.
- **Partners**: `PartnerSeat.email` (with `email_index`; one active seat per client is unique on `(client, email_index)`), `granted_by_email`, `revoked_by_email` and `PartnerClient.created_by_email` (with `created_by_email_index`) encrypted with the platform key. Seats are listed sorted by e-mail in memory.
- **Accounts**: `Invitation.email` (with `email_index`; index `(email_index, accepted_at)`) and `full_name`, `TrustedDevice.device_label`/`ip_address`/`user_agent`, `WebAuthnCredential.name` and `RecoveryCode.label` encrypted with the workspace key. The admin no longer searches labels and names. API types unchanged (serializers declare the fields).
- **Backlog**: `BacklogItem.description`, `reply`, `page_url`, `page_title`, `context` and `created_by_label` encrypted; admin search by request number only. `NoticeEmail.email` encrypted, unique through `email_index`, removed by domain through `email_domain_index`.
- **AI**: `AIEvent` content (`system_prompt`, `input_text`, `output_text`, `raw_response`), `error_message`, `error_detail` and `user_label`, and the actor labels of `AIKey` and `SkillVersion`, encrypted. The events API no longer searches `error_message`; the admin no longer searches `user_label`. The `run_agent` task gets its input, context and overlay sealed with the workspace key and returns its result sealed (`tripaulx.ai.tasks.sealing`): a database queue row holds no clear content; the API answers unchanged. Runtime failures are logged by class and frames, never by message. Agent and skill instructions and version notes stay clear (configuration).
- **Storage**: new object keys are `<prefix>/<32 hex>.<ext>`: the file name (personal) no longer appears in a key. Existing keys are untouched; projects that parsed the name out of a key must keep it in their own column and pass `download_name`.
- **Caches**: DRF throttle keys and the central start limit hold a hash of the IP, never the address; the central password lockout key derives from the e-mail index.
- `WorkspaceEvent` is append-only except for the retention purge, which empties personal values of old events.
- `vault.pii.migration_ops` became a package; its import path and names are unchanged.
- **Logs**: `RedactSecretsFilter` also masks CPF/CNPJ (formatted or bare 11/14 digits), IPv4/IPv6 addresses and tokens in `key=value` pairs, and redacts the formatted exception and stack of a record (an SMTP error carrying the recipient). The e-mail pattern takes every RFC 5322 local-part character (`o'brien@…`).
- `REST_FRAMEWORK["NUM_PROXIES"]` defaults to 1 in `rest_framework()`: behind more than one proxy, pass `NUM_PROXIES=2`.

### Fixed

- **Client address.** `tripaulx.vault.pii.network.client_ip` (central start limit,
  audit trail, sessions, trusted devices, entry passes) took the first
  `X-Forwarded-For` entry, which the client writes: anyone could pick the address
  that was limited and recorded. It now follows DRF's `NUM_PROXIES` like the
  throttles (the n-th hop from the end; `REMOTE_ADDR` with 0 or no header). Behind
  more than one proxy, set `NUM_PROXIES` in `rest_framework(...)`.

## [0.9.0] - 2026-12-02

Additive: existing clients keep working. Run `migrate_schemas`
(`tpsdk_accounts.0002` adds `Invitation.full_name`). Error bodies gain a `code` and the
central list gains `role`; the boolean flags of the errors are still sent.

### Added
- **Partners created by platform staff** (`tripaulx.partners`): one step instead of `bootstrap_workspace` + `create_workspace_admin` + `make_partner`.
  - Service `tripaulx.partners.services.platform`: `create_partner(name, owner_email, owner_name, slug?, actor, request?)` provisions the workspace, marks it partner and invites the owner (role owner) in one transaction; a failure after the schema exists leaves no workspace nor schema behind, and the e-mail leaves after the commit. Also `list_partners`, `find_partner`, `set_partner_active`, `resend_owner_invitation`.
  - API on the public schema, platform staff only (active `is_staff`, public JWT): `GET|POST /api/platform/partners/`, `PATCH /api/platform/partners/<id>/` `{active}`, `POST /api/platform/partners/<id>/resend-invitation/`. Mount `tripaulx.partners.api.urls_platform`; throttle scope `platform_staff`. Error codes `slug_taken`, `invalid_slug`, `reserved_slug`, `invalid_email`, `owner_joined`, `invitation_not_found`, `not_found`.
  - `manage.py create_partner --name --owner-email --owner-name [--slug] [--actor]` (audit actor `cli` by default). `make_partner` is unchanged.
  - Audit events `partner.created`, `partner.activated`, `partner.deactivated`, `partner.invitation_resent`.
- Invitations: `invitations.create_for_platform(...)`, the system path for an invitation with no member behind it (`invited_by` empty, the e-mail sent on commit). `Invitation.full_name` (migration `tpsdk_accounts.0002`, additive): the name given by whoever invited, used when the invitee types none.
- `tripaulx.central.api.views.staff.PlatformStaffAPIView`: the platform-staff gate (public schema, active `is_staff`) shared by staff entry and the partner endpoints.
- `workspace_url(None, workspace)` and `request_origin(None, host)` build an address without a request (management commands): no port, and the scheme of `default_scheme()`, `https` unless `DEBUG` is on and `SECURE_SSL_REDIRECT` off (the rule of the cookies' `Secure` flag).
- Web kit: `client.platform` (`createPlatformApi`, `publicSession`) with `partners.list/create/setActive/resendInvitation`, over a session of the public schema (`WorkspaceSession.login(email, password)` + `verifyMfa`; access token in memory, refresh in its cookie; never sent under `/<prefix>/`, and not part of the one-workspace rule). `SessionHost.refuses(url)`.
- `create_workspace_admin --email-proven`: the operator of the server vouches for the e-mail, so the first owner is listed at the central login without typing an e-mailed code first (proof `via="operator"`). The template's `./start` passes it.
- **Web kit** `@tripaulx/sdk-web` in `clients/web`: the headless TypeScript client of the central login and of the workspace sessions, with React 19 hooks. Projects vendor the folder and import it through an alias.
  - Core (no React): `createTripaulxClient`, the central API (`start`, `code`, `workspaces`, `password`, `passkeyOptions`, `passkeyVerify`, `enter`, `forget`, `forgetDevice`), `WorkspaceSession` (`redeem`, `verifyMfa`, `refresh`, `restore`, `logout`, `me`, `fetch`, `json`, `onChange`), the `CentralLoginController` state machine, `TripaulxApiError` and the WebAuthn helpers (base64url, `toRequestOptions`, `credentialToJSON`, `getAssertion`, `webauthnErrorKind`, options prefetched before the click).
  - React: `TripaulxProvider`, `useCentralLogin`, `useWorkspaceSession`, `useSwitchWorkspace`, `useCountdown`.
  - The access token only in memory, the refresh token only in its HttpOnly cookie, the central session in its cookie (or, without it, in memory), one workspace token at a time, single-flight refresh on 401.
  - CI job `web` (typecheck + vitest/jsdom); `scripts/check_file_size.py` covers `.ts`/`.tsx`.
- `tripaulx.core.spa`: `spa_urlpatterns()` serves a built front end (`SPA_INDEX`) on every non-API path of both URLconfs (path mode included: `/w/<id>/...`), with `Cache-Control: no-cache` and a strict `Content-Security-Policy` (`SPA_CSP`, default `DEFAULT_CSP`; outside path mode `connect-src` also allows the workspace origins). `SPA_EXCLUDE` keeps the API, the admin and the probes out. Off (404) while `SPA_INDEX` is empty.
- Errors of the accounts and central APIs carry a stable `code` next to `detail` (`invalid_credentials`, `ticket_expired`, `passkey_required`, `email_verification_required`, `invalid_code`, `code_locked`, `too_many_codes`, `session_expired`, `invalid_password`, `passkey_failed`, `passkey_unavailable`, `locked`, `password_required`, `pass_refused`, ...). `AccountsError` takes `code=`; each class has a default.
- Central lockouts say how long to wait: `locked` and `too_many_codes` carry `retry_after` (seconds) and the `Retry-After` header. The failed-unlock window now records when it started, so the answer is exact.
- The central workspace list carries `role` (`owner`, `admin` or `member`) of the account in each workspace.
- `GET /api/auth/config/` adds `central_login_enabled`, `central_session_cookie` and `refresh_cookie`.
- Docs: `docs/frontend.md` (+ pt-BR); error codes in `central.md` and `accounts.md`.

### Changed
- **Refresh cookie of the public schema renamed** to `<REFRESH_COOKIE_NAME>_public` (default `tpsdk_refresh_public`). In path mode the public cookie (path `/`) was also sent to every `/w/<id>/` under the same name, Django kept one value, and a staff member signed in on the public schema lost their workspace session. Workspace cookies keep `REFRESH_COOKIE_NAME`. Migration is automatic: a public cookie under the old name is still read on the public schema and replaced on the next refresh (or cleared on logout); a name that arrives twice counts its first value (the most specific path). Nothing to do in the web kit, which never reads the cookie.
- Workspace slugs: a slug whose schema already exists in the database (a leftover, or a schema that is not a workspace) is `slug_taken` (`is_slug_available`, `provision_workspace`); django-tenants would otherwise adopt that schema silently.
- Template: `config/urls_public.py` mounts `api/platform/partners/`.
- Template: both URLconfs end with `spa_urlpatterns()`; `APP_SPA_INDEX` (empty: off) in the settings and the `.env` examples, which also say that a front end on the web kit needs `APP_REFRESH_COOKIE=1` and `APP_CENTRAL_SESSION_COOKIE=1`; the generated `CLAUDE.md` and `docs/frontend.md` explain how a front end consumes the kit.
- Template: `STATICFILES_DIRS` registers only `frontend/dist/assets` (as `app/assets`), never the whole build, so `index.html` is not also published as `/static/app/index.html` without its Content-Security-Policy.

### Security
- Partner creation never drops a schema by hand: a failure is undone by the transaction alone (PostgreSQL DDL is transactional), so a schema that existed before, or one a concurrent request just created, is never touched.
- `resend-invitation/` is refused (`owner_joined`) as soon as any owner joined, and only ever resends the invitation the platform issued (no `invited_by`): an owner invitation made by the workspace's own owners is theirs.
- System check `tripaulx.E001`: two SDK cookies with the same name (`REFRESH_COOKIE_NAME`, its public form, `CENTRAL_SESSION_COOKIE_NAME`, `CENTRAL_DEVICE_COOKIE_NAME`).
- Web kit: a URL whose path holds an encoded `/` or `\` (`%2f`, `%5c`) is refused (`foreign_url`) by every session, the public one included, since a server may decode it into another workspace's path.
- System check `tripaulx.W001`: warns when `SPA_INDEX` sits inside a `STATICFILES_DIRS` folder (WhiteNoise would serve the page before any view, with no CSP and no framing protection).
- Central login in cookie mode (`CENTRAL_SESSION_COOKIE`): the trusted-browser token goes in its own `HttpOnly`, `SameSite=Strict` cookie (`CENTRAL_DEVICE_COOKIE_NAME`, default `tpsdk_central_device`) and never in a body; `start/` and `devices/forget/` read it from there (trusted origins only). `devices/forget/` accepts an empty body and clears the cookie.
- Web kit: sign-out also logs out every workspace unlocked in the central list (refresh cookies survive a reload); a logged-out or dropped session never refreshes by itself again; `fetch`/`redeem` check the normalised URL (no `../` or `%2e%2e` escape to another workspace); the login leaves `done` when its session signs out.

## [0.8.0] - 2026-12-02

Additive: an account that unlocks with its password behaves as it did on 0.7.
Run `migrate_schemas` (two new columns on the entry pass, in the public
schema). Subdomain projects that want the passkey at the central login pin
`WEBAUTHN_RP_ID` (`APP_WEBAUTHN_RP_ID`) to the parent domain; path mode needs
nothing.

> **Warning: pinning `WEBAUTHN_RP_ID` on a project that already has passkeys
> invalidates them in every workspace**, in the workspace's own passkey login
> too: they were made for each workspace's subdomain, and browsers do not offer
> a passkey for another RP ID. Before pinning, passkey-only accounts must turn
> password login back on, and everyone re-registers their passkeys afterwards.
> Otherwise leave it unset and accept `passkey: false` at the central login in
> subdomain mode.

### Added
- **A passkey at the central login**: a workspace of the central session can be unlocked with a passkey of the account in it instead of its password, so a passkey-only account can now use the central login and the switch.
  - `POST /api/central/passkey/options/` `{workspace}` answers `{options, expires_in}`; `POST /api/central/passkey/verify/` `{workspace, credential}` answers the updated `{workspaces}`. Both need the central session, with the throttle scope `central_passkey` (20/min).
  - Passkeys stay per account inside the workspace schema; the assertion is checked there, against the passkeys of the accounts listed for the proven e-mail, with the RP ID of the workspace address (one RP ID in path mode) or the pinned `WEBAUTHN_RP_ID`.
  - The challenge is kept on the server under the central session and the workspace, lasts `WEBAUTHN_CHALLENGE_TTL` and is single use, even when the check fails or two checks race.
  - Availability (`passkey`) and the origin check use the host of the central API request. A front end on another origin must list that origin in `WEBAUTHN_ORIGINS`, and its host must fall under the RP ID.
  - A failed passkey counts toward the same lockout as a wrong password.
  - The unlock ends with the session, when the account is deactivated or its e-mail changes, and when that passkey is removed. A new password does not end it.
  - The entry pass records the method and the passkey; redeeming it checks that the passkey is still there. A workspace unlocked with a passkey is not asked for the authenticator app code, as in the workspace's own passkey login.
  - Each workspace of the list carries `passkey`: whether it can be unlocked with a passkey from this page.
- `tripaulx.accounts.services.passkeys`: `assertion_options`, `check_assertion`, `store_challenge` and `pop_challenge`, for ceremonies with an explicit RP ID; the workspace passkey login now uses them.

### Changed
- `pop_challenge` is atomic: of two concurrent calls that read the same challenge, only the one whose delete removed it gets it (this also covers the workspace passkey login).
- `EntryPass` gained `method` (`password` or `passkey`) and `credential_id`; migration `tpsdk_central.0004_entry_pass_method`.
- Template: `tripaulx-sdk` pinned to `>=0.8,<0.9`; `.env.prod.example` lists `APP_WEBAUTHN_RP_ID` and `APP_WEBAUTHN_ORIGINS`.

## [0.7.0] - 2026-11-30

Additive: nothing changes until a project uses the new field or service. Run
`migrate_schemas` (one new table in the public schema). Production now needs
`VAULT_MASTER_KEY` (the template's `prod.py` refuses to start without it).

### Added
- **`tripaulx.vault`** (`tpsdk_vault`, public schema only): a data key and a search pepper per workspace.
  - Both are stored wrapped (AES-256-GCM) by `VAULT_MASTER_KEY`, which lives only in the environment, with the workspace and the version as associated data. A new workspace gets its key when it is created.
  - `tripaulx.vault.services`: `encrypt`, `decrypt` and `blind_index`, for the workspace of the connection by default. Ciphertexts are AES-256-GCM bound to the workspace: a value copied into another workspace does not decrypt there. A value that does not decrypt raises `VaultError`; it never turns into an empty value.
  - `tripaulx.vault.fields.EncryptedTextField` for models of workspace apps; look values up through a blind index column kept next to it.
  - Rotation: `manage.py rotate_workspace_key --schema <slug>` adds a data key version; old values still decrypt and blind indexes stay valid (the pepper is kept).
  - Master key change: put the former key in `VAULT_PREVIOUS_MASTER_KEYS`, set the new one and run `manage.py rewrap_workspace_keys`. `manage.py generate_vault_key` prints a new key.
  - Unwrapped keys are cached per process only after the transaction that read them commits.
  - Admin of key versions on the public schema, read-only, without the key material.
- Template: `APP_VAULT_MASTER_KEY` and `APP_VAULT_PREVIOUS_MASTER_KEYS`; `./start setup` generates the key locally and `prod.py` validates it. The Dockerfile passes a zero key to `collectstatic` at build time, like the field key; CapRover needs the real one on both apps.
- Guide: [docs/vault.md](docs/vault.md).

### Changed
- Template: `tripaulx-sdk` pinned to `>=0.7,<0.8`.

## [0.6.0] - 2026-11-30

Additive: with the default settings a project behaves as it did on 0.5. Run
`migrate_schemas` (new tables in the public schema only).

### Added
- **`tripaulx.partners`** (`tpsdk_partners`, public schema only): a workspace that creates and operates client workspaces.
  - `manage.py make_partner --schema <slug> [--off]`, or the admin of the public schema, decides which workspace is a partner.
  - API inside the partner workspace, for its owners and admins, at `api/partner/`: `workspaces/` (list, create) and `workspaces/<id>/seats/` (list, grant, revoke). It answers 404 in any other workspace. The partner is resolved from the schema of the request, never from a parameter.
  - Creating a client provisions the workspace and gives its creator the first seat, as owner.
  - A **seat** is a personal account of a partner member inside a client, created with **the same password record** as the member's own account and an e-mail proof derived from the member's. Changing or resetting the member's password updates every seat and ends its sessions; deactivating the member revokes every seat. Reactivating does not bring seats back.
  - Revoking a seat deactivates the account and ends its sessions. The only owner of a client is kept; a revoked seat granted again brings the same account back.
  - Read-only admin of clients and seats on the public schema.
- **Audit trail**: `WorkspaceEvent` (public schema, append-only) and `tripaulx.tenants.services.audit.record`. Creating a workspace, creating a client, granting and revoking seats and staff entries are recorded, with the actor's e-mail and schema. Read-only admin.
- **Platform staff entry** (`tripaulx.central`): with `CENTRAL_SUPPORT_EMAIL` set, active staff of the public schema list the workspaces (`api/central/staff/workspaces/`) and ask for a pass of kind `staff` (`api/central/staff/enter/`) into the workspace's support account. The answer on redemption is one access token with a `staff_actor` claim and no refresh token. Asking and entering are audited; deactivating the support account closes the door. `CENTRAL_SUPPORT_AUTOCREATE` creates the account in new workspaces.
- Central login: a workspace joined after the password was typed in the session (a seat just granted) is unlocked when its account holds the same password record.
- `tripaulx.accounts.signals`: `password_changed`, `member_deactivated` and `member_reactivated`. `tokens.access_for` issues an access token alone.
- Template: the partner route, `APP_SUPPORT_EMAIL` and `APP_SUPPORT_AUTOCREATE`.
- Guide: [docs/partners.md](docs/partners.md).

### Changed
- Template: `tripaulx-sdk` pinned to `>=0.6,<0.7`.

## [0.5.0] - 2026-11-30

Additive: with the default settings a project behaves as it did on 0.4. Run
`migrate_schemas` (two new migrations in the public schema).

### Added
- **Workspace routing by path.** `WORKSPACE_ROUTING` picks how a request finds its workspace: `subdomain` (the default, `<slug>.<BASE_DOMAIN>`), `path` (`<APP_HOST>/w/<id>/...` on one hostname) or `both`.
  - `Workspace.public_id` (UUID) is the id used in the path. It is opaque and is not a credential. Migration `tpsdk_tenants.0002` adds it and fills the existing rows.
  - `tripaulx.core.middleware.TenantMiddleware` mounts the tenant URLconf under the prefix, so `reverse()` and absolute URLs keep it. Unknown, malformed and inactive ids all answer 404.
  - In `both` mode the prefix is only read on a hostname of the public schema, never on a workspace's own hostname.
  - `tripaulx.tenants.services.routing` (`mode`, `uses_path`, `uses_subdomain`, `match_path`, `workspace_path`) and, in `services.domains`, `workspace_url`, `workspace_url_template` and `app_host`.
  - Options `WORKSPACE_PATH_PREFIX` (`w`) and `APP_HOST` (the hostname of path-routed workspaces; it joins the public domains).
  - In `path` mode a new workspace gets no `Domain` row; `bootstrap_workspace` follows the same rule.
- Signup and the workspace lookup answer with `workspace_id`; `GET /api/auth/config/` answers with `workspace_routing` and `workspace_url_template`. `workspace_url` and `api_url` follow the routing mode.
- Template: `APP_WORKSPACE_ROUTING`, `APP_WORKSPACE_PATH_PREFIX` and `APP_HOST`.
- Guide: [docs/routing.md](docs/routing.md).
- **`tripaulx.central`** (`tpsdk_central`, public schema only): one login for people who belong to several workspaces, and the switch between them. It works in every routing mode.
  - API at `api/central/` (public schema): `start/` (e-mail), `code/`, `workspaces/`, `password/`, `enter/` and `forget/`. Inside a workspace, `api/auth/enter/` redeems the pass.
  - The central side **never issues a token of a workspace**. It mints a single-use entry pass (60 seconds, only its hash is stored) and the workspace checks everything again before issuing its own tokens.
  - A workspace is listed only where the account **proved** the e-mail (a code typed or an invitation accepted), and the list is checked again on every read. Being registered with an address is not enough.
  - The central session lives on the server (12 hours). A workspace is unlocked with the password of the account in it, and locks again when the password changes, the account is deactivated or its e-mail changes. Accounts holding the very same password record are unlocked together.
  - The e-mail step answers the same for every address; codes, wrong passwords and requests per IP are limited.
  - An account with an authenticator app is still asked for its code after the pass; a passkey-only account cannot be unlocked with a password.
  - Options `CENTRAL_*` (see `tripaulx/central/conf.py`); throttle scopes `central_start`, `central_code`, `central_password`, `central_enter` and `central_read`.
  - Guide: [docs/central.md](docs/central.md).
- Signal `tripaulx.accounts.signals.email_proven` (`user`, `via`), sent when an e-mailed code is typed or an invitation is accepted. The login method `central` joins the ones of `user_logged_in_2fa`.
  - **Trusted browser**: `trust_device` on `code/` returns a `device_token` that skips the e-mail code on that browser for 30 days. It never skips the password. `devices/forget/` revokes it.
  - **Admin** of proofs, sessions, trusted browsers and passes on the public schema only, read-only.
- **Tokens in `HttpOnly` cookies** (both off by default), for browser front ends:
  - `REFRESH_COOKIE` moves the refresh token of every login answer into a `Secure`, `SameSite=Strict` cookie scoped to the workspace (`/`, or `/w/<id>/` in path mode); `token/refresh/` and `logout/` read it.
  - `CENTRAL_SESSION_COOKIE` does the same for the central session, limited to the central endpoints.
  - A request with an `Origin` must come from the same origin or from one in `CORS_ALLOWED_ORIGINS` or `CSRF_TRUSTED_ORIGINS`.
- Template: the two central routes, `APP_CENTRAL_LOGIN_ENABLED`, `APP_CENTRAL_ORIGINS`, `APP_REFRESH_COOKIE` and `APP_CENTRAL_SESSION_COOKIE`.

### Changed
- Template: `tripaulx-sdk` pinned to `>=0.5,<0.6`.

## [0.4.0] - 2026-11-25

Additive: a new app with its own tables. Existing projects only need the new
route (and `migrate_schemas`) to use it.

### Added
- **`tripaulx.backlog`** (`tpsdk_backlog`, per workspace): requests sent from any screen with a crop of that screen.
  - API at `api/v1/backlog/`: `permission/`, `items/` (send, list, read, handle, soft delete, `screenshot/`) and `settings/` (who is notified, who may send, trusted domains, outside addresses).
  - The screen crop is redrawn without metadata and stored **encrypted** through `tripaulx.storage`. Without a file key a request with a crop answers 503 and stores nothing; a text-only request still goes through.
  - E-mails are a signal only (number, kind and link), sent to the chosen users and to confirmed outside addresses, one message per recipient.
  - Outside addresses need a **trusted domain** (added with the password or a passkey of the admin) and a **3-digit code** (15 minutes, 5 attempts, kept as an HMAC).
  - **Web components** for the page and the capture flow, served from `static/tripaulx/backlog/backlog.js`: `<tripaulx-backlog-page>` and `<tripaulx-backlog-capture>`. Plain ES modules, English and pt-BR, themed with CSS custom properties. This is the first front-end code in the SDK.
  - A DEBUG-only playground (`tripaulx.backlog.urls`) to try the components.
  - Options `BACKLOG_PAGE_PATH`, `BACKLOG_SCREENSHOT_MAX_BYTES`, `BACKLOG_SCREENSHOT_MAX_INPUT_PIXELS`, `BACKLOG_SCREENSHOT_MAX_SIDE`, `BACKLOG_MAX_TRUSTED_DOMAINS` and `BACKLOG_MAX_NOTICE_EMAILS`.
  - Throttle scopes `backlog_submit`, `backlog_reauth`, `backlog_email_code` and `backlog_email_confirm`.
  - Guide: [docs/backlog.md](docs/backlog.md).
- `ENUM_NAME_OVERRIDES` names for the two `status` enums (`EventStatusEnum`, `RequestStatusEnum`), so the OpenAPI schema validates without warnings.
- Template:
  - the backlog API route and, while `DEBUG` is on, the playground at `/backlog/`;
  - `tests/test_backlog.py`.
- Repository: `scripts/check_file_size.py` also covers `.js`, `.mjs` and `.css` (vendored files are skipped); CI runs the Node tests of the components.

### Changed
- Template: `tripaulx-sdk` pinned to `>=0.4,<0.5`.

### Third-party
- [modern-screenshot](https://github.com/qq15725/modern-screenshot) 4.7.0 (MIT) is vendored unchanged for the screen capture.

## [0.3.0] - 2026-11-16

Everything here is additive: with the default settings a project behaves as
it did on 0.2.

### Changed (dependencies)
- Minimum versions raised to the current releases, so a new install can no longer resolve an older, unpatched one:
  - Django `>=6.0.10` on the 6.0 series and `>=6.1.3` on 6.1 (6.1.0 to 6.1.2 are excluded);
  - django-tenants `>=4.0.4,<5` (it was `<4`);
  - djangorestframework `>=3.18.3`, simplejwt `>=5.5.1`, drf-spectacular `>=0.30`, psycopg `>=3.3.9`, cryptography `>=50.0.2`, nh3 `>=0.3.7`, python-dotenv `>=1.2.4`, qrcode `>=8.2`, webauthn `>=3.0.1`;
  - extras: boto3 `>=1.44`, pillow `>=13`, openai `>=3.52`, anthropic `>=2.9`.
- Template: Django `>=6.1.3`, gunicorn `>=27.0.1`.

### Added
- **Account registration inside a workspace.** `POST /api/auth/register/` creates a member without an invitation, for consumer products. Off by default (`REGISTRATION_ENABLED`).
  - `REGISTRATION_PROFILES` declares the kinds of account and the user-model fields each one requires or accepts; `REGISTRATION_FIELDS` and `REGISTRATION_PROFILE_FIELD` complete it.
  - Extra fields are validated by the project's own `User` model fields. Access fields (`role`, `is_staff`...) can never be written.
  - New signal `user_registered` (`user`, `profile`, `extra`).
- **`MFA_POLICY`**: `always` (default), `privileged` (staff, owners and admins) or `optional`. A user with an authenticator app is always asked.
- **`EMAIL_VERIFICATION_REQUIRED`** (default `True`). Off, signup and registration create verified accounts and answer with a `session`.
- Signup answers with `workspace_name`, `api_url` and `session` too.
- `GET /api/auth/config/` (anonymous): the flags a client needs before rendering its auth screens.
- `GET /api/auth/workspaces/<slug>/` (public schema): whether a workspace exists or the address is free. New throttle scope `auth_lookup`.
- `tripaulx.tenants.services.domains`: `workspace_origin`, `workspace_origin_template` and `request_origin`.
- `tripaulx.tenants.services.schemas.workspace_schemas` (it lived in `tripaulx.ai.services.retention`, where it stays importable).
- `tripaulx.mail`:
  - `email_available()` tells whether sent e-mail reaches anyone;
  - `send_test_mail` management command;
  - a DEBUG-only preview (`tripaulx.mail.urls`) and `register_sample` for the project's own e-mails.
- Template:
  - `APP_EMAIL_VERIFICATION_REQUIRED`, `APP_MFA_POLICY` and `APP_REGISTRATION_ENABLED`;
  - the e-mail preview route;
  - production no longer points at SMTP on `localhost` when `MAIL_HOST` is empty: messages are dropped until a provider is configured.

## [0.2.2] - 2026-10-07

### Added
- `POST /api/workspace/members/<id>/reactivate/` (owners and admins) gives a deactivated member access again, with the same role. Owner rules apply: only an owner reactivates an owner. Service: `tripaulx.accounts.services.members.reactivate`.

## [0.2.1] - 2026-10-06

### Fixed
- The public schema's Django admin no longer fails with `relation "tpsdk_ai_aisettings" does not exist`. The AI admins (settings, agents, skills, keys, events) are now hidden outside workspace schemas, where their tables live, and answer their permission checks there without querying the database.

### Added
- `tripaulx.core.admin_scope`: `PublicSchemaAdmin` and `WorkspaceSchemaAdmin` ModelAdmin mixins that keep a model to the schemas where its table exists.

## [0.2.0] - 2026-10-04

### Changed (breaking API)
- Signup requires `full_name` and `password_confirm`. The full name fills `first_name`/`last_name`.
- Password reset confirm, password change and invitation acceptance require the confirmation: `password_confirm` / `new_password_confirm`.
- Passwords are validated against the person (e-mail, first and last name) everywhere, including signup, so `UserAttributeSimilarityValidator` applies before the user exists. Errors carry `field: "password"` or `field: "password_confirm"`.

### Added
- `GET /api/auth/password/rules/` (anonymous) returns the active password rules, translated.
- `create_workspace_admin` management command:
  - asks for full name, e-mail and the password twice, shows the rules and repeats on failure;
  - creates a verified owner with Django admin access;
  - options `--role`, `--no-superuser`, `--password-stdin` and `--if-none`.
- Template:
  - `./start setup` asks for the first workspace's owner when run in a terminal (onboarding);
  - `./start admin` creates more administrators.
- The `new-project` skill collects the owner's full name and e-mail and creates the owner. It prefers the user typing the password in their own terminal.
- Claude Code plugin marketplace (`tripaulx`) with the `tripaulx-builder` plugin:
  - the `new-project` skill creates, sets up and verifies a project from the template;
  - the `update-project` skill applies template and SDK updates.

## [0.1.0] - 2026-10-03

First release.

### Core and settings
- `tripaulx.core`:
  - `BaseModel` (UUID primary key, audit timestamps, soft delete) with `AliveManager`;
  - `TenantMiddleware`, which answers `/healthz` and `/readyz` before tenant lookup and skips static files;
  - log redaction of e-mails, tokens, keys and one-time codes;
  - `AppSettings`, which reads the single `TRIPAULX` options dict;
  - test helpers `TenantTestCase` and `TenantAPITestCase`.
- `tripaulx.core.crypto`: Fernet field encryption with `FIELD_ENCRYPTION_KEY`. Production refuses to start without a valid key.
- `tripaulx.settings`: helpers for `.env` loading, app lists, middleware, logging and hosts. The `rest` module adds `rest_framework()`, `simple_jwt()` and `spectacular()`.

### Workspaces
- `tripaulx.tenants`:
  - `Workspace` and `Domain`, one PostgreSQL schema per workspace, served at `<slug>.<base domain>`;
  - slug rules with reserved names;
  - `bootstrap_workspace`, idempotent;
  - `provision_workspace` and the `workspace_created` signal.

### Accounts
- `tripaulx.accounts`:
  - e-mail login with mandatory 2-step verification: authenticator app (TOTP), or a 6-digit e-mail code;
  - recovery codes and trusted devices;
  - passkeys (WebAuthn) with a passkey-only mode;
  - password reset and change, both of which end every session;
  - JWTs bound to the workspace schema.
- Public sign-up (`POST /api/auth/signup/`) creates the workspace, its schema, its domain and the owner.
- Workspace members and invitations (`/api/workspace/`): owner, admin and member roles; the last owner is always kept.
- `tripaulx.mail`: Mailgun backend with an encrypted key and a fallback backend, configured through Django 6.1 `MAILERS`, with branded e-mail templates projects can override.

### Storage
- `tripaulx.storage` (extra `tripaulx-sdk[storage]`):
  - S3-compatible storage with keys scoped to each workspace;
  - client-side envelope encryption: AES-256-GCM, 1 MiB authenticated chunks, a key per file;
  - a configurable upload policy: MIME allowlist with magic-byte checks, size limits, image pixel limit;
  - the `generate_file_key` and `check_bucket` commands.

### AI
- `tripaulx.ai` (extras `tripaulx-sdk[openai]`, `[anthropic]`, `[ai]`):
  - OpenAI (Responses API) and Anthropic (Messages API) behind a pluggable provider registry;
  - per-workspace settings with a daily cost cap;
  - one encrypted key per provider, with history;
  - agents (specialist, or coordinator with a team), versioned skills, and usage events with cost, tokens, latency and errors;
  - reports and a dashboard;
  - background runs through `django.tasks`.
- Shared model catalog in the public schema (`tripaulx.ai.catalog`), seeded with current OpenAI and Anthropic models and prices, plus `ai_sync_catalog`.
- API `/api/v1/ai/`: settings, keys and agent/skill writes are owner/admin only, event content is admin only, and runs are throttled.
- Content retention with `ai_purge_content` and the `purge_ai_content` task.

### Legal
- `tripaulx.legal`:
  - generic English and pt-BR documents: terms of use, privacy policy (LGPD and GDPR), risk matrix, incident response plan, incident register, incident record template, data inventory, governance backlog;
  - placeholders filled from `LEGAL_CONTEXT`, and project overrides from `LEGAL_CONTENT_DIRS`;
  - Markdown rendered to sanitized HTML;
  - restricted and public APIs, and `legal_check`.

### Project template (Copier)
- Settings split into chunks.
- `users` app.
- `./start` and `./pg`; `./start` generates the local keys.
- Smoke tests.
- CapRover deploy:
  - one `python:3.13-slim` image running as web (gunicorn) or worker (`db_worker`), non-root, with `collectstatic` at build and a healthcheck;
  - `./deploy prod [web|worker|all]`;
  - `.env.prod.example` and `.env.deploy.example`.
- Guides (en and pt-BR) for deployment with wildcard subdomains (Cloudflare + Origin CA + nginx), accounts, storage, AI and legal.
- pt-BR translations for every user-facing string.

### Repository
- CI:
  - lint, file size and translation checks;
  - SDK matrix (Python 3.12/3.13 × Django 6.0/6.1 × PostgreSQL 16/17);
  - end-to-end template render with OpenAPI validation and `check --deploy`;
  - Docker build and boot test;
  - shellcheck;
  - gitleaks.
- Release workflow with PyPI Trusted Publishing.
- README (en and pt-BR) with diagrams in the tripaulx design system.

[Unreleased]: https://github.com/tripaulx/tripaulx-builder-init/compare/v0.2.2...HEAD
[0.2.2]: https://github.com/tripaulx/tripaulx-builder-init/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/tripaulx/tripaulx-builder-init/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/tripaulx/tripaulx-builder-init/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/tripaulx/tripaulx-builder-init/releases/tag/v0.1.0
