# Changelog

All notable changes to **tripaulx-sdk** and the project template are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.18.0] - 2026-12-27

The notification center: new app `tripaulx.notifications`
(`tpsdk_notifications`), in every workspace schema. Guide:
`docs/notifications.md`.

### Added
- **`notify(user, kind, title, ...)`**: stores a notification (title and text
  encrypted) and, after the commit, sends it by e-mail and push from the worker.
  With `key`, an event never notifies the same person twice.
- **Kinds** declared by the project (`register_kind`): tone, channels, which are
  opt-in and which cannot be turned off. E-mail and push carry only the name of
  the kind and a link, unless the kind has `preview`.
- **API** at `/api/v1/notifications/`: list with a cursor, `unread/`, `read/`
  and `preferences/`. New throttle scope `notifications` (120/min).
- **Push** for native apps: `PUT`/`DELETE /api/native/v1/notifications/device/`
  binds the token to the session; signing out drops it. Firebase Cloud Messaging
  (Android) and APNs (iOS, no third-party SDK in the app). Needs
  `tripaulx-sdk[push]` and the credentials; system check `tripaulx.E009`.
- **Web kit 0.2.0**: `useNotifications`, `NotificationCenter` and
  `createNotificationsApi`.
- Retention: `purge_personal_data` deletes notifications older than
  `NOTIFICATIONS_RETENTION_DAYS` (180).

### Upgrading
- Raise the pin to `tripaulx-sdk>=0.18,<0.19`, mount the two routes (see the
  guide) and run `migrate_schemas`: it creates three tables. Nothing is sent
  until the project registers a kind and calls `notify`. A project with its own
  `notifications` app keeps working; the guide explains how to move.

### Fixed
- Template docs (deployment, en and pt-BR): the container filter of 0.17.2,
  `name=<app>.`, is a regular expression, so it also matched `<app>-worker` and
  `<app>-redis`, and `head -1` could pick the Redis container. The commands now
  use `name=^<app>\.` and `name=^<app>-worker\.`.

## [0.17.2] - 2026-12-07

### Fixed
- Template docs (deployment, en and pt-BR): CapRover 1.16 names containers
  `<app>.<n>.<id>`, so `docker ps -f name=srv-captain--<app>` found nothing and
  the daily cron jobs never ran. The commands now filter on `name=<app>.` (the
  worker on `<app>-worker.`, with dashes, not the project slug). Debian cloud
  images ship without `cron`: the guide says to install it.

## [0.17.1] - 2026-12-07

### Fixed
- Template: `redis` is now a dependency. `prod.py` switches the cache to
  Django's `RedisCache` when `REDIS_URL` is set, but the client was missing, so
  every cache call in production (throttles, passkeys, the preview gate)
  answered 500 with `ModuleNotFoundError: No module named 'redis'`. Projects:
  `uv add "redis>=5.2"`. A template test guards it.

## [0.17.0] - 2026-12-04

The public site: pages rendered on the server with React islands, built for
search engines, link previews and AI agents. New app `tripaulx.site`
(`tpsdk_site`), in every schema. Everything is inert until configured; a
project gets it with the SDK middleware list and the template's settings.

### Added
- **Vite islands** (`{% load tripaulx_vite %}`): `{% vite_entry %}` emits an
  entry's stylesheets (shared chunks included), `modulepreload` links and module
  script with the CSP nonce; a stylesheet entry renders a `<link>`. `vite_asset`,
  `vite_css`, `vite_preload` return URLs; `{% vite_hmr %}` wires the dev server
  (`VITE_DEV_SERVER`, DEBUG only). The manifest (`VITE_MANIFEST`) is read from
  outside the published folder and re-read when it changes.
- **The sources never ship.** System checks: `tripaulx.W005` when the manifest
  is in a static folder; `tripaulx.E007` (`W006` with DEBUG) when a `.map`,
  `.ts` or `.tsx` would be published.
- **Native CSP.** `django.middleware.csp.ContentSecurityPolicyMiddleware` joins
  the SDK middleware list (no header until `SECURE_CSP` is set).
  `tripaulx.settings.csp.content_security_policy()` returns a nonce-based policy
  (`dev_server=` for Vite) and `swagger_ui_policy()` the API docs' one.
- **SEO** (`tripaulx.site.seo`): a registry per schema with a `"*"` default and
  global sitemaps; `/robots.txt` (AI search allowed, training crawlers denied,
  `Content-Signal`), `/sitemap.xml` with real `lastmod`, hreflang and images;
  `SeoMeta` and `{% seo_head %}` (canonical, Open Graph, Twitter); JSON-LD that
  cannot break out of its `<script>`; `PublicFacts` and `{% organization_jsonld %}`.
- **AI agents (GEO / LLMO)** (`tripaulx.site.agents`): every public HTML page as
  Markdown on `Accept: text/markdown`, `?mode=agent` or `<page>.md` (the last
  two `noindex` with a canonical `Link`), with `Vary: Accept` and a `Link` to
  `/llms.txt` and `/sitemap.xml`; the site's `agent_note`; a 404 that points at
  both indexes; `LlmsIndex` and `LlmsFull` (pages rendered from inside, cached);
  the `site` context processor (`site.agent`, `site.crawler`, `site.lazy_load`);
  301s for the trust paths agents try (`AGENT_TRUST_ALIASES`). Markdown comes
  from `markdownify` and `beautifulsoup4` (both MIT), new dependencies.
- **Pre-launch gate** (`PREVIEW_MODE`, `PREVIEW_CODE`): "coming soon", unlock with
  `?preview` and a code (an HMAC cookie; changing the code revokes access; wrong
  codes limited per address), `noindex` everywhere except
  `PREVIEW_INDEXABLE_PATHS`. Check `tripaulx.E008` without a code.
- **The old site's redirects**: a `Redirect` table per workspace (admin), looked
  up only on a 404 and cached, keeping campaign queries; `manage.py
  import_redirects <csv> --schema <slug> [--dry-run]` checks every line (empty,
  self, chains) before saving anything.
- `tripaulx.site.static.immutable_file_test` for WhiteNoise: Vite's hashed names
  are cached for a year as `immutable`.
- Google Consent Mode v2 partial (`tripaulx/site/consent_mode.html`).
- Template:
  - `static_src/` with Vite 8, React 19, TypeScript and Tailwind 4, an example
    island and `templates/site/base.html` / `home.html`;
  - the Dockerfile builds the front end in a Node stage and the image keeps only
    `static_build/`; `./start setup` installs and builds it, `./start front`
    rebuilds on save, `scripts/check.sh` type-checks it;
  - `SECURE_CSP`, the `csp` and `site` context processors, the site routes in
    both URLconfs, the API docs on `SpectacularSwaggerSplitView` with their own
    policy, and `APP_VITE_DEV_SERVER`, `APP_SITE_NAME`, `APP_PREVIEW_*`;
  - `scripts/check_file_size.py` enforces the file-size convention on code
    (`.py`, `.sh`, `.js`, `.ts`, `.css`): a warning over 150 lines, a failure
    over 300; `scripts/check.sh` (and so `./deploy`) runs it.

### Changed
- The built front end moved from `frontend/dist/` to `static_build/` (sources
  in `static_src/`); `/static/app/assets/` is unchanged.
- The repository's `scripts/check_file_size.py` no longer counts the template's
  rendered documentation (`*.md.jinja`): the limits are for code.

### Upgrade (projects)

1. `uv lock --upgrade-package tripaulx-sdk` (pin `>=0.17,<0.18`) and
   `migrate_schemas` (`tpsdk_site 0001`: the redirects table, nothing dropped).
2. `copier update` brings `static_src/`, the Dockerfile stage and the settings.
   By hand otherwise: add `django.template.context_processors.csp` and
   `tripaulx.site.agents.bots.site` to the context processors,
   `*site_urlpatterns()` first in both URLconfs, `SECURE_CSP =
   content_security_policy()`, and serve the API docs with
   `csp_override(swagger_ui_policy())`.
3. A front end built to `frontend/dist/` moves to `static_build/` (or point
   `STATICFILES_DIRS` and `VITE_MANIFEST` at it).
4. With `SECURE_CSP` set, inline `<script>` tags need `nonce="{{ csp_nonce }}"`.

## [0.16.0] - 2026-12-04

### Added
- **One workspace on the apex or on its own domain.** `BOOTSTRAP_DOMAINS`
  (tenants) lists fixed hostnames of `BOOTSTRAP_WORKSPACE`, the first one
  primary. `bootstrap_workspace` (`./start setup`, every deploy) points them at
  the workspace instead of `<slug>.<BASE_DOMAIN>` and makes the first primary
  again on every run, so a deploy no longer hands the primary back to the
  subdomain. With `WORKSPACE_ROUTING="both"` and the public schema on another
  `BASE_DOMAIN` (e.g. `platform.example.com`), a single-workspace product is
  served on `example.com` with no subdomain, no path and no wildcard. See
  `docs/routing.md`.
- System checks `tripaulx.E006` (a listed hostname is also served by the public
  schema) and `tripaulx.W004` (the setting cannot take effect: no
  `BOOTSTRAP_WORKSPACE`, or `subdomain`/`path` mode).
- Template: `APP_BOOTSTRAP_DOMAINS` (comma-separated) fills
  `BOOTSTRAP_DOMAINS` and is added to `ALLOWED_HOSTS` in local and production.

## [0.15.0] - 2026-12-04

Stage 3 of the native clients: device keys and app attestation. Everything is
off or optional by default: a project without apps sees no change.

### Added
- **Device keys** (`services.sessions.device_keys`). A native sign-in may send
  `X-Device-Key` (`es256:<P-256 public key>` from the Secure Enclave or the
  Android Keystore, or `appattest:<key id>`); the session is bound to it and
  every refresh needs `X-Device-Proof` (`<unix seconds>.<signature>` of
  `tpsdk-refresh:<seconds>:<sha256 hex of the refresh token>`). Without a valid
  proof the refresh answers 401 `device_proof_required` / `device_proof_invalid`
  and changes nothing; `device_proof_failed` is signalled.
  `NATIVE_DEVICE_KEY` (`"optional"`; `"required"` refuses sign-ins without a
  key: 400 `device_key_required`), `NATIVE_DEVICE_PROOF_SKEW` (300 s).
- **App attestation** of every native sign-in, where native sessions open:
  `ATTESTATION_MODE` `off` (default), `report` (record on the session and
  signal `attestation_failed`) or `enforce` (403 `attestation_required` /
  `attestation_failed`; a crashing verifier fails closed). Routes
  `api/native/v1/auth/attest/challenge/` (single-use challenge bound to the
  installation) and `attest/key/` (register an App Attest key); evidence in
  `X-Attestation`.
- Verifiers (`ATTESTATION_VERIFIERS`, pluggable): **App Attest**, checked
  offline against Apple's embedded root (chain, nonce, App ID, environment
  `APP_ATTEST_ENVIRONMENT`, growing counter; keys in the new `AttestedKey`
  model); **Play Integrity**, decoded by Google
  (`PLAY_INTEGRITY_CREDENTIALS`, extra `tripaulx-sdk[attest-google]`) and
  judged against `MOBILE_APPS["android"]` and `PLAY_INTEGRITY_DEVICE_VERDICTS`.
- Session list: `device_bound` and `attestation`. `GET /api/auth/config/`:
  `attestation_mode` and `native_device_key`. Check `tripaulx.W003` when
  attestation is on and a platform cannot pass. Throttle `native_attest`
  (30/min). `cbor2` is now a direct dependency (it already came with
  py_webauthn).

### Upgrade (projects)

1. `migrate_schemas`: `tpsdk_accounts 0009_device_keys_and_attestation` (the
   `AttestedKey` table and two `AuthSession` columns with database defaults;
   nothing dropped, safe during a rolling deploy).
2. Optional environment (template names): `APP_NATIVE_DEVICE_KEY`,
   `APP_ATTESTATION_MODE`, `APP_ATTEST_ENVIRONMENT`,
   `APP_PLAY_INTEGRITY_CREDENTIALS`.
3. Template: the SDK pin is `tripaulx-sdk>=0.15,<0.16`.

## [0.14.0] - 2026-12-04

Stage 2 of the native clients: associated domains, passkeys in the apps, the
routes a universal link opens, and a minimum app version. No migration.

### Added
- **`MOBILE_APPS`** (`tripaulx.core.mobile`): the project's iOS app ids and
  Android packages with their certificate fingerprints. Every host serves
  `/.well-known/apple-app-site-association` and `/.well-known/assetlinks.json`
  from it (JSON, no redirect, no tenant lookup; 404 without an app of that
  platform). `MOBILE_LINK_PATHS` lists the paths that open the app (default:
  the invitation link, also under `/w/*/`). `check` refuses a malformed app id
  or fingerprint (`tripaulx.E005`).
- **Native passkeys.** `api/native/v1/auth/passkey/login/{begin,complete}/`,
  `passkey/register/{begin,complete}/` and
  `api/native/v1/central/passkey/{options,verify}/`. A native route accepts
  only the origins the apps sign (`https://<rp id>` for iOS,
  `android:apk-key-hash:<…>` per Android certificate), never the request's
  own; without `MOBILE_APPS` every passkey of an app is refused and the
  central login lists `passkey: false`.
- `WEBAUTHN_REQUIRE_UV` (default `False`): demand user verification in every
  passkey ceremony, web and app.
- Native routes a universal link opens: `auth/invitations/accept/` (link
  invitations), `auth/password/reset/` and `auth/password/reset/confirm/`, and
  `auth/signup/` on the public hosts (`tripaulx.accounts.api.urls_native_public`).
- **`NATIVE_MIN_VERSIONS`** (`{"ios": "2.1", "android": "2.1"}`): an app older
  than its platform's minimum, or one that sends no `X-Client-Version`, gets
  426 `client_update_required` with `min_version` on every native route.
- `GET /api/auth/config/` gains `native_min_versions` and `mobile_link_paths`.

### Fixed
- A workspace signup from a native route opened the owner's session with the
  installation indexed in the public schema, so the app could not refresh it
  in the new workspace.

### Upgrade (projects)

1. **Public URLconf**: mount the native signup next to the native accounts
   routes (new projects have it):
   `path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native_public"))`.
2. **Environment** (template names, add them to `.env*` and
   `base_parts/tripaulx.py`): `APP_IOS_APP_IDS`, `APP_ANDROID_PACKAGE`,
   `APP_ANDROID_CERT_FINGERPRINTS`, `APP_NATIVE_MIN_IOS`,
   `APP_NATIVE_MIN_ANDROID`, `APP_WEBAUTHN_REQUIRE_UV`. All optional.
3. `.well-known` joins `SPA_EXCLUDE`: a project that served its own
   `/.well-known/...` through the front-end catch-all serves it another way.
4. Template: the SDK pin is `tripaulx-sdk>=0.14,<0.15`.

## [0.13.0] - 2026-12-04

Turns off the acceptance of tokens issued before sessions, as announced in 0.11.0.
No migration, no new setting.

### Changed
- **`SESSION_LEGACY_TOKENS` defaults to `False`.** An access or refresh token
  without a session (`sid`) answers `401 session_revoked`; a refresh token is no
  longer adopted into a session. Absence of the claim never counts as permission.

### Upgrade (projects)

1. **From 0.11.x or 0.12.x** (sessions already in place): nothing to do. Every
   token issued by those releases carries a session; legacy refresh tokens from
   0.10.x expired long ago (12 hours).
2. **From 0.10.x or older, straight to this release**: everyone signed in is
   signed out on deploy. To avoid it, set `"SESSION_LEGACY_TOKENS": True` in
   `TRIPAULX` for the first deploy and remove it 12 hours later (the refresh
   lifetime), or upgrade through 0.12 first.
3. **Code that mints tokens with SimpleJWT directly** (`RefreshToken.for_user`,
   `AccessToken.for_user`) now gets refused tokens: use
   `tripaulx.accounts.services.tokens.tokens_for`, `refresh_for` or `access_for`,
   which open a session.
4. Template: the SDK pin is `tripaulx-sdk>=0.13,<0.14`.

## [0.12.4] - 2026-12-03

### Fixed
- The DEBUG e-mail preview (`/__mail/<name>/`) has its own Content Security
  Policy (inline styles and images, no script, like a mail client): under a
  project's strict `SECURE_CSP` it showed the e-mails without their styles.

## [0.12.3] - 2026-12-03

### Added
- E-mail brand settings: `EMAIL_ACCENT_COLOR` and `EMAIL_ACCENT_TEXT_COLOR`
  colour the buttons and links of every e-mail; `EMAIL_LOGO_WIDTH` and
  `EMAIL_LOGO_HEIGHT` show a wordmark at its own proportions (only a square
  logo is rounded). A bad value never reaches the markup and fails `check`
  with `tripaulx.E004`. Defaults keep the e-mails as they were.
- The informative invitation e-mail gets a "Go to the sign-in page" button
  (the address stays written below it).

## [0.12.2] - 2026-12-03

### Fixed
- pt-BR subject and heading of the informative invitation e-mail: "Você recebeu
  um convite" instead of the masculine "Você foi convidado".

## [0.12.1] - 2026-12-03

Small additions to the invitations of 0.12.0 (no migration). Released as a patch
because 0.13.0 is reserved for turning `SESSION_LEGACY_TOKENS` off.

### Added
- `POST /api/workspace/invitations/<id>/resend/` (owner/admin): e-mails a pending
  invitation again and restarts its validity; it keeps its address, role, name
  and author. In link mode the token is rotated (the previous link stops
  working). Only an owner resends an owner invitation. Service:
  `invitations.resend(actor, pk, origin=..., workspace=...)`.
- `full_name` on `POST /api/workspace/invitations/` (optional; prefills the
  invitee's name on first access) and in the invitation list.
- Web kit: after `code_required`, once the new code is typed, the controller
  sends the same invitation input again (kept in memory only; dropped when the
  person leaves the code step or signs out), so the person neither picks the
  invitation again nor retypes the form.

## [0.12.0] - 2026-12-03

### Added
- **Informative invitations** (`INVITATION_MODE = "informative"`; the default
  `"link"` keeps today's behaviour). The invitation e-mail is never a key to the
  account: it says who invited, to which workspace, with which role and for how
  many days, and names the central login page (`INVITATION_ENTRY_URL`, `{origin}` =
  the public host). No token, no link with a token, no code. The invited person
  proves the e-mail with the central code, finds the invitation in the workspace
  list (an entry with `invitation: {expires_at, full_name}`; `role` is the invited
  one), and accepts it at `POST /api/central/invitations/accept/` (native mirror
  `/api/native/v1/central/invitations/accept/`) with the full name (required), the
  new password twice and the fields of `INVITATION_FIELDS`
  (`{"required": (...), "fields": (...)}`, user-model fields validated by the model,
  like registration; protected fields never written). The account is created with
  a verified e-mail and the invited role, the invitation is claimed atomically, the
  proof is recorded (`email_proven`, `via="central_invitation"`) and the workspace
  is left unlocked, so `enter/` issues the pass. Same lockout and throttle as the
  password unlock. Applies to `create` and `create_for_platform`.
- Accepting needs a central session **opened by a code typed for it**
  (`CentralSession.opened_by`: `code` or `device`). A session a trusted browser or
  app installation opened may list invitations but answers 403 `code_required`;
  `central/start/` takes `require_code: true` to ignore the device token (body or
  cookie) and e-mail a code anyway. A unique value another account holds (the tax
  id) counts toward the unlock lockout there; the answer stays the one registration
  gives.
- New error codes: `invitation_link_disabled` (403, `POST /api/auth/invitations/accept/`
  in informative mode), `invitation_invalid` (400, central acceptance of an
  invitation that is gone or not for this e-mail) and `code_required` (403, central
  acceptance from a trusted-device session).
- `GET /api/auth/config/` answers `invitation_mode` and `invitation_fields`
  (`{required, optional}`).
- Public table `tpsdk_central.PendingInvitation`: the global blind index of an
  invited e-mail, the workspace schema, the invitation id and the expiry. Written and
  removed in the transaction that creates, replaces, revokes or accepts the
  invitation (new signals `invitation_issued`, `invitation_closed`), only in
  informative mode; every listing checks the invitation again inside its schema.
  Purged at expiry (`purge_personal_data`, rule `central.invitations`) and rebuilt by
  `reindex_personal_data --global`.
- E-mail template `invite_notice` (`.txt` and `.html`, with a preview sample).
- System check `tripaulx.E003`: unknown `INVITATION_MODE`, or an `INVITATION_FIELDS`
  entry that is protected or not a field of the user model.
- Web kit: `central.acceptInvitation(workspaceId, {fullName, password,
  passwordConfirm, fields})`, `CentralWorkspace.invitation`, the `invitation` step of
  the login controller and `acceptInvitation` in `useCentralLogin`;
  `AuthConfig.invitationMode` and `invitationFields`; `central.start(email,
  {requireCode})`. On `code_required` the controller goes back to the `code` step
  without the device token. Existing shapes unchanged.

### Fixed
- **Throttles of signed-in users were shared across workspaces**: DRF keys them
  by the bare user id, which repeats in every schema, so "user 1" of every
  workspace filled one bucket. `UserRateThrottle` and `ScopedRateThrottle` now
  key a signed-in client by `<schema>:<user id>` (`core.throttling.user_ident`).
  Counters restart once at upgrade.

### Changed
- CI and release workflows use `actions/checkout@v7`.
- `tripaulx.accounts.services.invitations` is a package (`issue`, `accept`,
  `modes`); the module's names are re-exported, imports keep working.
  `profiles.clean_values(required, optional, data)` is the field validation shared
  by registration and invitations.
- An address with an informative invitation counts as known when the central code
  is sent (`CENTRAL_UNKNOWN_SENDS_PER_HOUR` does not cap it).
- Revoking an invitation is a conditional update (still pending, not accepted, not
  revoked): a revoke that loses a race to an acceptance answers 404 and changes
  nothing; `invitation_closed` is only sent by the update that closed it. (The soft
  delete no longer goes through `Model.save`, so a project tracking `Invitation`
  with django-simple-history gets no history row for it.)
- `profiles` raises `ValueTaken` (a `SignupError`, same answer) for a unique
  personal value already in use.
- Web kit: the login controller's store moved to `core/login-store.ts` and entering
  a workspace to `core/login-enter.ts` (internal; the public API is unchanged).

### Upgrade (projects)

1. **Migrations.** Run `migrate_schemas`: `tpsdk_central 0009_pending_invitation`
   creates a new table in the public schema and `0010_central_session_opened_by`
   adds `CentralSession.opened_by` with a database default (`device`), so the
   previous release keeps inserting sessions during a rolling deploy. Sessions
   open at the upgrade count as device sessions: they cannot accept an invitation
   until the person types a new code. Nothing is dropped or renamed.
2. **Nothing changes by default.** `INVITATION_MODE` defaults to `"link"`: the same
   e-mail, the same `invitations/accept/` route. The workspace list only gains the
   optional `invitation` key in informative mode; the config gains two keys.
3. **Switching a project to informative mode:**
   - set `APP_INVITATION_MODE=informative` (template) or
     `TRIPAULX["INVITATION_MODE"] = "informative"`, and `INVITATION_ENTRY_URL` to the
     page of the front end that runs the central login (default `{origin}/`);
   - optionally `INVITATION_FIELDS` with the fields asked on first access (e.g.
     `{"required": ("tax_id",), "fields": ("display_name", "birth_date")}`);
     `manage.py check` refuses a protected or unknown field;
   - the front end handles the `invitation` entry of the central list (vendored web
     kit: copy `clients/web/src`, then render the `invitation` step);
   - after the deploy, run `reindex_personal_data --global` once: it indexes the
     invitations still pending, so they show up in the central list.
4. **Invitations already sent with a link are refused** in informative mode: their
   link answers 403 `invitation_link_disabled` (the token route is closed for every
   token). The invitations themselves stay valid until they expire: after step 3's
   reindex the person enters through the central login and accepts there. A project
   that never runs the reindex can re-send them (a new invitation replaces the old).
   Switching back to link mode re-opens the links of invitations that have not
   expired (their tokens were e-mailed before); invitations created in informative
   mode never had a token sent, so they can only be accepted in informative mode or
   re-sent.
5. **Projects that override the invitation e-mail**: informative mode uses the new
   template `invite_notice` (context: `url`, `inviter`, `workspace`, `role`,
   `days`, plus `app_name` and `logo_url`); `invite` stays the link e-mail.
6. **Pre-session tokens are still accepted** (`SESSION_LEGACY_TOKENS` stays `True`
   in this release). 0.11.0 announced the switch for the next minor release; it
   moves to 0.13.0, so a project upgrading from 0.10.x straight to this release
   signs nobody out. Upgrade through 0.12 before 0.13.

## [0.11.0] - 2026-12-03

The native clients design (`docs/design/native-clients.md`), in three stages.
Stage A: four fixes of the web flows and a stable `code` on every error answer.
Stage B: one session per signed-in device (`AuthSession`), refresh-token families
with reuse detection, access tokens that die the moment their session is revoked,
and endpoints to list and end sessions. Stage C: native iOS/Android apps get their
own routes under `/api/native/v1/` (off by default), with no cookies, browsers
refused and every session tied to the app installation. Nobody is logged out by
the upgrade. Guide for app developers: `docs/mobile.md`.

### Upgrade (projects)

1. **Migrations.** Run `migrate_schemas` (shared, then every schema):
   `tpsdk_accounts 0005_passkey_handle` (new table), `0006_backfill_passkey_handles`
   (one random handle per existing account, batches of 500, resumable, reverse is a
   no-op) and `tpsdk_central 0007_entry_pass_bind` (`EntryPass.bind_hash`, with a
   database default). Nothing is dropped or renamed; the previous release keeps
   working during a rolling deploy.
2. **Error bodies gain keys.** With `rest_framework()` the SDK `EXCEPTION_HANDLER`
   (`tripaulx.core.api.exception_handler`) is on: every error answers
   `{detail, code, ...}`. Validation errors keep their field keys and add
   `code: "invalid"`, `detail` (first message) and `fields`; a field named `code`,
   `detail` or `fields` is only inside `fields`. A 401 now carries
   `not_authenticated`, `authentication_failed` or `token_not_valid` (a client that
   derived `unauthorized` from the status gets the real code); DRF throttles answer
   `code: "throttled"` with `retry_after`; 403 `permission_denied`, 404 `not_found`,
   405 `method_not_allowed`. With `DEBUG` off an unexpected error answers 500
   `{detail, code: "server_error"}` (logged, and still sent to
   `got_request_exception` for error trackers) instead of Django's HTML page. Front
   ends that list every array of an error body as a field keep working; read
   `fields` to get a field named `code`. Vendored web kit: copy
   `clients/web/src/core/errors.ts`. A project with its own `EXCEPTION_HANDLER` keeps
   it; the SDK's account and central errors still carry their code.
3. **Anonymous auth routes ignore a stale bearer** (login and its steps, passkey
   login, e-mail verification and resend, password reset, registration, signup,
   invitation acceptance): an expired `Authorization` header no longer answers 401
   there.
4. **Passkeys.** New registrations use a random user handle per account. Existing
   passkeys keep working. Passkeys an authenticator already replaced because of the
   old handle (two workspaces sharing an RP ID, same primary key) cannot be restored:
   people register them again.
5. **Entry pass bound to the browser** (cookie mode only: `CENTRAL_SESSION_COOKIE` or
   `REFRESH_COOKIE`). `central/enter/` and `staff/enter/` set an `HttpOnly` nonce
   cookie (`CENTRAL_PASS_BIND_COOKIE_NAME`, default `tpsdk_pass_bind`; it joins the
   `tripaulx.E001` name check), and the workspace refuses the pass without it. The
   workspace must be same-site with the central host (true by subdomain and by path);
   custom domains, a central host outside `BASE_DOMAIN`, single-label base domains
   (`localhost`) and body mode stay unbound. Tests or scripts that mint a pass in
   cookie mode and redeem it from another client must carry the cookie.
6. **OpenAPI.** Regenerate API clients: the auth and central endpoints now document
   their real answers and errors. The central component `CodeRequest` is now
   `CentralCodeRequest` (`tripaulx.central.api.serializers` is a package;
   `CodeSerializer` stays as an alias of `CentralCodeSerializer`).
7. **Sessions (stage B).** `migrate_schemas` creates `tpsdk_accounts
   0007_auth_session` (a new table in every schema; nothing else changes). **Nobody is
   logged out**: while `SESSION_LEGACY_TOKENS` is on (the default in this release),
   access tokens issued before the upgrade are accepted until they expire and their
   refresh tokens are adopted into a session on the first refresh. A rolling deploy
   is safe: a rotation by the previous release keeps the generation claim and is
   accepted as current. `SESSION_LEGACY_TOKENS` is meant to default to `False` in the
   next minor release; after that a token without a session is refused.
8. **Web sessions get a maximum age**: 30 days (`SESSION_WEB_MAX_AGE`; the template
   reads `APP_WEB_SESSION_MAX_DAYS`, add it to your `.env` files and
   `base_parts/tripaulx.py`). Before, a browser that refreshed at least every 12 hours
   stayed signed in forever. Sessions adopted at upgrade start their 30 days then.
9. **Use a shared cache in production** (Redis, `REDIS_URL` in the template). A
   revocation writes the session state to the cache; with a per-process cache
   (`LocMemCache`) the other processes keep accepting the access token for up to
   `SESSION_STATE_CACHE_SECONDS` (60). `check --deploy` notes it
   (`tripaulx.I002`), and warns (`tripaulx.W002`) when the native API is on.
10. **Refresh tokens are now a family.** Using a refresh token older than the
    previous one (or the previous one after the 30-second grace window) revokes the
    session: 401 `session_revoked`. Clients keep only the latest refresh token
    (including the one `password/change/` answers) and never retry with an old one.
    `token/refresh/` answers 401 `session_expired` for an expired refresh token
    (before: `token_not_valid`). Any bearer route answers 401 `session_revoked` for
    an access token of an ended session. The vendored web kit needs no change (it
    signs out on any refused refresh).
11. **Token helpers open sessions.** `tokens.tokens_for(user)` and
    `tokens.refresh_for(user)` open a web session (method `internal`);
    `tokens.access_for(user)` opens one that ends with its single access token. Code
    that minted tokens with SimpleJWT directly (`RefreshToken.for_user`) must use
    these helpers: such tokens carry no session and stop working once legacy tokens
    are off. New tokens are not written to SimpleJWT's `OutstandingToken`; tests that
    checked `BlacklistedToken` after ending sessions should check
    `AuthSession.revoked_at` instead. Keep `flushexpiredtokens` in the cron while
    legacy tokens exist, and `purge_personal_data` now also deletes ended sessions
    after `SESSION_RETENTION_DAYS` (30).
12. **Native routes (stage C).** `migrate_schemas` runs `tpsdk_accounts
    0008_trusted_device_installation` (`TrustedDevice.installation`) and
    `tpsdk_central 0008_native_clients` (`client_kind` and `installation` on
    `CentralSession`, `CentralDevice` and `EntryPass`). All columns are added with a
    database default (`web`, empty), so existing rows stay web rows and the previous
    release keeps working during a rolling deploy.
13. **Mount the native routes** (they answer 404 until the flag below is on):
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
14. **Keep native routes out of CORS**: `CORS_URLS_REGEX = r"^/api/(?!native/).*$"`
    in `base_parts/rest.py` (was `r"^/api/.*$"`). Apps need no CORS, and a browser
    then never gets an `Access-Control-Allow-Origin` for them.
15. **New env keys** (`.env` examples and `base_parts/tripaulx.py`, which now
    imports `get_env_int`): `APP_NATIVE_API=0` (`NATIVE_API_ENABLED`),
    `APP_NATIVE_ACCESS_MINUTES=15` (`SESSION_NATIVE_ACCESS_SECONDS`),
    `APP_NATIVE_REFRESH_DAYS=30` (`SESSION_NATIVE_IDLE_SECONDS`),
    `APP_NATIVE_SESSION_MAX_DAYS=90` (`SESSION_NATIVE_MAX_AGE`). Set
    `APP_NATIVE_API=1` **only with a shared cache** (`REDIS_URL`): "sign out this
    device" must reach every process at once (`check --deploy` warns,
    `tripaulx.W002`).
16. **Project docs**: the template's `CLAUDE.md` gains a "Native apps" section (apps
    use `/api/native/v1/` only, tokens in the Keychain/Keystore, hybrid apps are
    browsers). Web routes, web shapes and the web kit do not change.
17. **`sessions/revoke-others/` answers `legacy_remaining`** (`{revoked,
    legacy_remaining}`). It is `true` when the caller's access token is from before
    sessions and old refresh tokens were left alive (one of them is the caller's):
    refresh, then call it again. Generated clients pick the new field up on
    regeneration; nothing breaks without it.
18. **Regenerate API clients again**: errors document `field` (the input to fix
    on a refused step); register and signup list `password_rejected`; the second
    factor settings (`mfa/recovery-codes/`, `totp/confirm/`, `totp/disable/`) and
    `passkey/password-login/` document their real answers and 401s; native
    `central/start/` and `central/code/` require `session`
    (`NativeCentralOpenedResponse`), native `central/devices/forget/` requires
    `device_token`, `CentralWorkspace.role` is the `WorkspaceRoleEnum`, and the
    native `logout/` documents its bearer as optional. `docs/mobile.md` says what
    `v1` may add (enum values, error codes, optional fields) and how clients must
    tolerate it.

### Added
- `tripaulx.core.api`: `exception_handler` (default `EXCEPTION_HANDLER` of
  `rest_framework()`) and `service_error_response`; `envelope.validation_body`.
- `PasskeyHandle` (`tpsdk_accounts`) and `services.passkeys.handles` (`handle_for`,
  `matches`).
- `tripaulx.central.services.pass_binding` and `EntryPass.bind_hash`; option
  `CENTRAL_PASS_BIND_COOKIE_NAME`.
- Sessions (`tpsdk_accounts`): `AuthSession` and `ClientKind`; the
  `services.sessions` package (open, refresh with rotation and reuse detection,
  revoke, logout, the cached per-request state, legacy adoption); endpoints
  `GET /api/auth/sessions/`, `DELETE /api/auth/sessions/<id>/`,
  `POST /api/auth/sessions/revoke-others/`, and `{"everywhere": true}` on `logout/`;
  signals `session_revoked` and `refresh_reuse_detected`; audit event
  `auth.refresh_reuse`; `AuthSessionAdmin` (read-only, "Revoke" action); purge rule
  `accounts.auth_sessions`; system check `tripaulx.W002` (deploy); errors
  `session_revoked` and `session_expired` (401); settings `SESSION_WEB_MAX_AGE`,
  `SESSION_REUSE_GRACE_SECONDS`, `SESSION_STATE_CACHE_SECONDS`,
  `SESSION_RETENTION_DAYS`, `SESSION_LEGACY_TOKENS`; throttle scope `auth_sessions`
  (30/min). Template: `APP_WEB_SESSION_MAX_DAYS`.
- OpenAPI: response serializers (`accounts.api.serializers.responses` and `.config`,
  `central.api.serializers.output`), the `Error` component, `accounts.api.openapi`
  (`errors()` and one decorator per endpoint) and `central.api.openapi`;
  `X-Central-Session` documented on the central steps. The SDK tests generate both
  URLconfs with `spectacular --validate --fail-on-warn` and check real answers
  against the documented ones.
- Native API (`/api/native/v1/`, stage C): `tripaulx.accounts.api.urls_native`
  (login, second factor, e-mail verification, registration, password change,
  refresh, logout, sessions), `tripaulx.central.api.urls_native` (the central login
  steps) and `tripaulx.central.api.urls_native_workspace` (the native pass
  redemption, `auth/enter/`); `accounts.api.native` (`NativeMixin`, the per
  installation throttle, the native schema and
  `accounts.api.native.schema_urls`, one URLconf for client code generation). Every
  native route: 404 while `NATIVE_API_ENABLED` is off, 403 `browser_not_allowed`
  for `Origin` or any `Sec-Fetch-*` header, 400 `installation_id_required` without
  a valid `X-Installation-Id`, no cookie in or out, tokens and their lifetimes
  (`access_expires_in`, `refresh_expires_in`, `session`) in the body.
- Native sessions: client kind `ios`, `android` or `unknown` (`X-Client-Platform`),
  app version and device name (`X-Client-Version`, `X-Device-Name`, encrypted);
  the installation id is kept as a blind index only (purpose `installation`, new
  normalizer in `vault.pii.normalize`). A native session, trusted device, central
  session or entry pass only works for the installation that got it.
- Settings `NATIVE_API_ENABLED` (`False`), `SESSION_NATIVE_ACCESS_SECONDS` (900),
  `SESSION_NATIVE_IDLE_SECONDS` (30 days), `SESSION_NATIVE_MAX_AGE` (90 days),
  `CENTRAL_NATIVE_ENTER_PATH` (`/api/native/v1/auth/enter/`); throttle scopes
  `native_refresh` (600/min per IP) and `native_installation` (60/min per
  installation); `native_api_enabled` in `GET /api/auth/config/`; system check
  `tripaulx.I002` (per-process cache, native API off).
- Docs: `docs/mobile.md` (app developers' guide) and native sections in accounts,
  central, routing and privacy (each with its Portuguese version).

### Changed
- `AccountsErrorMixin` builds its answer with `service_error_response` (same body).
- Every login, the entry-pass redemption, signup, registration, invitation acceptance
  and e-mail verification open a session; tokens carry `sid` and `gen`.
  `TenantJWTAuthentication` refuses access tokens of ended sessions.
  `token/refresh/` is an SDK view (no longer SimpleJWT's `TokenRefreshView`);
  `ROTATE_REFRESH_TOKENS` and `BLACKLIST_AFTER_ROTATION` no longer apply to it.
- Password change keeps the caller's session and rotates it (same `sid`, next
  generation); reset, change, member deactivation and partner seat removal revoke
  sessions (`passwords.end_sessions(user, reason, keep)`), not only blacklisted
  refresh tokens. `tokens.blacklist_all` revokes every session.
- The support session of platform staff is an access-only session: the workspace
  can revoke it.
- The refresh cookie's `Max-Age` is the lifetime of the token in it.
- Anonymous account views set `authentication_classes = []`.
- `passes.issue` and `support.issue` take `bind_hash`; `passes.redeem` checks it.
- Central services read the client of the request: on native routes the central
  session comes from `X-Central-Session` only and the trusted-device token from the
  body only; a session, trusted browser or pass of the other channel or of another
  installation answers like an unknown one. A refresh token presented on the other
  channel (web on native, native on web) or by another installation revokes its
  session (`cross_channel`, `installation_mismatch`).
- `tripaulx.W002` (per-process cache) is a warning only when the native API is on;
  otherwise it is the note `tripaulx.I002`, so a single-process deploy without
  Redis passes `check --deploy`.
- Web kit: `fieldsOf` also reads the `fields` map of the envelope.
- Error answers built by hand in `ai`, `backlog` and `legal` carry a `code`
  (`invalid`, `not_found`, `unavailable`); the `days` (AI events report) and
  `provider` (AI keys) field errors are raised, so they get the validation envelope.

### Fixed
- **Refresh cookie overwritten by an error answer** (since the cookie mode
  shipped): a 400 of `token/refresh/` (for example a request from an untrusted
  origin, or without the cookie) carries a `refresh` field error, and that error
  text was written into the refresh cookie, replacing the valid token and signing
  the person out. Only successful answers with a token string set the cookie now.
- **Passkey user handle** collided across workspaces: it was `str(user.pk)`, which
  repeats in every schema, so with one RP ID for several workspaces (path routing or
  a pinned `WEBAUTHN_RP_ID`) registering in one workspace replaced the passkey of
  "the same user" of another. The handle is now random per account; an assertion's
  `userHandle`, when sent, must be the account's handle or the legacy one. The
  registration challenge key also carries the schema (two schemas no longer
  overwrite each other's challenge).
- **Invitation link in path mode** opened the public schema (the host without
  `/w/<id>`), where the token does not exist. It now uses the workspace URL when
  workspaces are routed by path (`path` and `both` modes); by subdomain it is the
  request host, as before.
- **Entry pass usable from another machine**: a script injected in the central page
  could mint a pass and redeem it elsewhere. In cookie mode it is now bound to the
  browser that asked for it.
- **OpenAPI** of the login and central endpoints: request serializers documented as
  responses, no error responses, `X-Central-Session` missing, and the `CodeRequest`
  component collision (a warning that made `--fail-on-warn` fail).
- Errors without a `code` (validation, authentication, permission, throttling, 404).
- **Logout, password change and member deactivation did not stop access tokens**:
  they blacklisted refresh tokens only, so an access token kept working for up to
  30 minutes. They now revoke the session, and its access tokens stop at once.
- **Concurrent refreshes raced** (two tabs could fork a session into two chains):
  the session row is locked during a refresh.
- **Native `logout/` with `everywhere` accepted an old refresh token**: a rotated
  token (plus the installation id) signed out every session, web included, and was
  never reported. Only the current generation (or the previous one inside the grace
  window) proves identity now; an older one revokes its family as `reuse` with the
  `refresh_reuse_detected` signal and the audit entry.
- **A legacy refresh token presented again after the grace window** only answered
  `token_not_valid`, leaving whoever adopted it first with a live session. The
  adopting session is now revoked as `reuse` and reported.
- **A cache miss racing a revocation** could cache "active" over the "revoked" the
  revocation wrote on commit, so the session's access tokens kept working for up to
  `SESSION_STATE_CACHE_SECONDS`. "active" is now only cached where nothing is.
- **Two concurrent revocations of one session** overwrote each other's reason (a
  `reuse` could become `logout`) and sent `session_revoked` twice.
- **Deleting a session in the admin** skipped the revocation: its cached state kept
  accepting access tokens for up to a minute. Deleting now revokes first.
- **A global pepper rotation signed native staff apps out**: on the public schema the
  installation was compared against the current pepper's index only (sessions,
  password change, trusted devices). The previous peppers' indexes match too now.
- **The backlog playground filled the session list**: each page view opened an
  access-only session listed as a device. Access-only `internal` sessions are no
  longer listed (they can still be revoked).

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
