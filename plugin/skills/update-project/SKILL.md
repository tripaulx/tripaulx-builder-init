---
name: update-project
description: Update an existing tripaulx-builders project to the latest tripaulx-builder-init template and tripaulx-sdk release (copier update, uv lock upgrade, migrations, tests). Use when the user wants to upgrade, update or sync a project that was created from the tripaulx template or depends on tripaulx-sdk.
argument-hint: "[template-version, e.g. v0.8.0]"
allowed-tools: Bash(git status*) Bash(git diff*) Bash(git ls-remote *) Bash(uvx copier *) Bash(uv lock *) Bash(uv sync*) Bash(./start *) Bash(uv run python manage.py makemigrations --check*) Bash(uv run python manage.py generate_vault_key) Bash(uv run python manage.py generate_pii_pepper) Bash(uv run python manage.py encrypt_personal_data --check)
---

# Update a tripaulx-builders project

Run this from the project root. The root must contain `.copier-answers.yml`; if it
does not, the project was not generated from the template, so stop and explain.

Arguments: `$ARGUMENTS`. This is an optional template tag (for example `v0.8.0`). The
default is the latest tag, which matches the latest published SDK release;
`git ls-remote --tags https://github.com/tripaulx/tripaulx-builder-init` lists them.

## 1. Preconditions

- `git status --porcelain` must be empty. Copier needs a clean tree to compute and show its diff. If the tree is dirty, ask the user to commit or stash first; never stash on their behalf.
- Read `CHANGELOG.md` in the template repository for the versions between the project's `_commit` (in `.copier-answers.yml`) and the target. Summarise the changes for the user, breaking ones first: https://github.com/tripaulx/tripaulx-builder-init/blob/main/CHANGELOG.md
- When the jump crosses any of the versions 0.4 to 0.8, also go through the upgrade notes at the end of this file.

## 2. Template

```bash
uvx copier update --trust --defaults            # latest tag
uvx copier update --trust --defaults --vcs-ref v0.8.0   # a specific tag
```

- Resolve any conflict markers or `.rej` files. **Keep the project's own changes**, especially business apps, `PROJECT_*_APPS` and project-specific settings, and take the template's infrastructure changes.
- Show the user `git diff --stat` and the important hunks.

## 3. SDK

```bash
uv lock --upgrade-package tripaulx-sdk && uv sync
```

The template pins `tripaulx-sdk` to a minor range (for example `>=0.8,<0.9`). Moving
to the next minor version comes with the template update that changes that pin.

## 4. Verify

1. `./start setup` runs the migrations: shared schema, bootstrap, every workspace. It
   uses `migrate_schemas`, never plain `migrate`; in production the image's
   `entrypoint.sh` runs `migrate_schemas --shared` and then `migrate_schemas` on deploy.
2. `./start test` must pass.
3. `uv run python manage.py makemigrations --check --dry-run` must report no changes.

If a new SDK migration would drop or rename a field, stop and show it to the user
before applying anything. Projects never lose data without explicit confirmation.

## 5. Hand over

Summarise what changed (template files, SDK version from → to, new environment
variables to add in CapRover, on **both** the web and the worker app). Offer to
commit, with the message `chore: update from tripaulx-builder-init <version>`.

## Upgrade notes (0.4 and later)

0.4 to 0.9 are additive: with the default settings a project behaves as it did
before. The personal-data release after 0.9 is not (encrypted columns, a new
required secret). Every one adds migrations, so `migrate_schemas` must run (step 4).

- **0.4, backlog.** `tripaulx.backlog` with its route at `/api/v1/backlog/`. A request with a screen crop needs `APP_FILE_ENCRYPTION_KEY` (storage); without it only text requests go through.
- **0.5, routing and central login.**
  - New `APP_WORKSPACE_ROUTING` (`subdomain` default, `path`, `both`), `APP_HOST` and `APP_WORKSPACE_PATH_PREFIX`. Migration `tpsdk_tenants.0002` adds `Workspace.public_id` and fills existing rows. Nothing changes until the mode does.
  - Moving an existing project to `path` or `both`: existing `Domain` rows stay (used again in `both`); clients must build addresses from `workspace_url` / `workspace_url_template` (`GET /api/auth/config/`), never by hand; path mode needs no wildcard DNS or certificate. Read the browser notes in `docs/routing.md` first.
  - `tripaulx.central` (one login and workspace switch) is on by default through the template routes: `APP_CENTRAL_LOGIN_ENABLED`, `APP_CENTRAL_ORIGINS`, and the opt-in cookies `APP_REFRESH_COOKIE` and `APP_CENTRAL_SESSION_COOKIE`.
- **0.6, partners and audit trail.** `tripaulx.partners` (route `/api/partner/`, `manage.py make_partner --schema <slug>`), personal seats in client workspaces, `WorkspaceEvent` audit trail, and audited platform staff entry with `APP_SUPPORT_EMAIL` / `APP_SUPPORT_AUTOCREATE`.
- **0.7, vault: production needs a new secret.** `APP_VAULT_MASTER_KEY` is **required** in production: `prod.py` refuses to start without it.
  - Before deploying, generate one (`uv run python manage.py generate_vault_key`) and set it on the web and the worker app in CapRover. Locally `./start setup` fills it in `.env.local`.
  - Keep it in a password manager as well. Losing it loses every vault-encrypted value; changing it needs `APP_VAULT_PREVIOUS_MASTER_KEYS` and `manage.py rewrap_workspace_keys` (see `docs/vault.md`). Never replace it casually.
  - Existing workspaces get their key on first use; new ones when they are created.
- **0.8, passkey at the central login.** A passkey can sign in at the central login as well. Follow the 0.8.0 entry of the changelog for its migrations, settings and routes, and check that the front end of the central login offers it.
  - Path mode needs nothing. Subdomain mode offers it only with `APP_WEBAUTHN_RP_ID` pinned to the parent domain.
  - **Pinning `APP_WEBAUTHN_RP_ID` on a project that already has passkeys invalidates them in every workspace**, its own passkey login included. Ask the user first. If they pin it, passkey-only accounts must turn password login back on before the deploy, and everyone re-registers their passkeys. Otherwise leave it unset (`passkey: false` at the central login).
  - A central front end on another origin must also be listed in `APP_WEBAUTHN_ORIGINS`.
- **After 0.9, personal data encrypted at rest: production needs a new secret, and data migrations run.** Follow the upgrade section of the changelog entry.
  - `APP_PII_INDEX_PEPPER` is **required** in production. Generate it (`uv run python manage.py generate_pii_pepper`) and set it on the web and the worker app **before** the deploy that migrates: the migrations compute indexes with it. Locally `./start setup` fills it in `.env.local`. Keep it in a password manager too.
  - The project's own `users` app needs the two migrations of the template (`users/migrations/0002_personal_data.py` and `0003_encrypt_personal_data.py`): Copier brings them; if the project already has a `0002`, rename them after its latest migration and fix their `dependencies`.
  - Search the project's code for lookups the encrypted fields refuse: `email__icontains`/`startswith`, `order_by("email")`/`order_by("first_name")`, raw SQL on those columns. Replace them with exact lookups and sorting in Python before migrating.
  - After the deploy, `uv run python manage.py encrypt_personal_data --check` must report nothing left; the entrypoint already runs `--pending`. Add `purge_personal_data` to the daily cron (see `docs/deployment.md`).
- **0.18, notification center.** `tripaulx.notifications` with its routes at `/api/v1/notifications/` and `/api/native/v1/notifications/`. If the project has its own app on the first route, keep that route as it is and follow "Moving from an app of your own" in `docs/notifications.md` with the user. Push needs `tripaulx-sdk[push]` and the `APP_FCM_*` / `APP_APNS_*` credentials on the web and the worker app.
