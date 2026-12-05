---
name: new-project
description: Create a new tripaulx-builders project (multi-tenant Django 6.1 + django-tenants on tripaulx-sdk, with workspaces routed by subdomain, by path on one host or both, mandatory 2FA, passkeys, central login, partner workspaces, a vault per workspace, AI providers, encrypted storage, legal documents and CapRover deploy) from the tripaulx-builder-init Copier template, then set it up and verify it runs. Use when the user wants to start, scaffold, bootstrap or initialize a new tripaulx project, a new SaaS backend on tripaulx-sdk, or "a new project like the tripaulx base".
argument-hint: "[project-name] [target-directory]"
allowed-tools: Bash(uv --version) Bash(node --version) Bash(uvx copier *) Bash(pg_isready *) Bash(git init*) Bash(git add *) Bash(git commit *) Bash(git ls-remote *) Bash(./start setup) Bash(./start test*) Bash(./pg *)
---

# Create a tripaulx-builders project

The project is generated from the public template
`gh:tripaulx/tripaulx-builder-init` and depends on
[`tripaulx-sdk`](https://pypi.org/project/tripaulx-sdk/) from PyPI. It is backend
only: a DRF API and the Django admin.

Each workspace has its own PostgreSQL schema. A request finds its workspace by
**subdomain** (`<slug>.<domain>`, the default), by **path** on one hostname
(`<host>/w/<id>/`) or **both**; see step 2 for choosing the mode.

Arguments: `$ARGUMENTS`. They are an optional project name, then an optional target
directory. The directory defaults to the slug of the name, inside the current
working directory.

## 1. Check prerequisites

Run these checks and stop with a clear explanation if one fails:
- `uv --version` must work. If it does not, tell the user to install uv
  (`curl -LsSf https://astral.sh/uv/install.sh | sh`).
- `pg_isready -h 127.0.0.1` must print "accepting connections".
  - PostgreSQL 16+ is required, because django-tenants needs schemas; SQLite does not work.
  - On macOS with Homebrew, `brew services start postgresql@16` starts it.
  - The project's `./pg ensure` creates the role and the database, connecting as the OS user.
- `node --version` should be 22 or newer, for the public site's front end
  (`static_src/`, built by Vite). Without it `./start setup` still works and
  warns; suggest `brew install node`.
- The target directory must not exist, or must be empty. Never overwrite files.

## 2. Collect the answers

Ask only for what the user has not given already. Offer the defaults and accept them
when the user says so.

| Copier key | Ask | Default |
|---|---|---|
| `project_name` | Project name | from `$ARGUMENTS` |
| `project_slug` | Python/database identifier | name lowercased, spaces/dashes → `_` |
| `base_domain` | Production apex domain; in subdomain mode workspaces are served at `<slug>.<domain>` | `example.com` |
| `initial_workspace` | Slug of the first workspace | `main` |
| `language_code` | Default language, `pt-br` or `en` | `pt-br` |
| `time_zone` | Time zone | `America/Sao_Paulo` |
| `default_from_email` | Sender address | `noreply@<base_domain>` |

The slug must match `^[a-z][a-z0-9_]{1,40}$`. The first workspace slug must be 3-30
lowercase letters, digits or `_`, start with a letter, and avoid reserved names (`www`,
`api`, `app`, `admin`, `mail`, `static`, `demo`, `test`...).

Also ask **how workspaces are addressed**. It is not a Copier question: it is set in
`.env.local` after generation (step 4) and in production's environment.

| Mode | Address of a workspace | Infrastructure |
|---|---|---|
| `subdomain` (default) | `https://acme.example.com/` | wildcard DNS record and wildcard certificate |
| `path` | `https://app.example.com/w/<id>/` | one hostname, **no wildcard DNS or certificate** |
| `both` | its own domain when it has one, the path otherwise | both of the above |
| apex (`both` + fixed domains) | one workspace on `https://example.com/` itself, no subdomain, no path | only the listed hostnames; the public schema moves to another host |

The apex setup suits a product with a single workspace (a marketplace): the public
schema always owns `APP_BASE_DOMAIN` and its `www`, so `APP_BASE_DOMAIN` becomes a
platform host (e.g. `platform.example.com`) and `APP_BOOTSTRAP_DOMAINS` (SDK 0.16+)
gives the first workspace its fixed hostnames.

The `<id>` is the workspace's opaque `public_id` (a UUID), never its slug. Path mode
suits a single front end on one origin; read the browser notes in the routing guide
(refresh token in an `HttpOnly` cookie, one access token in memory, a strict CSP).

## 3. Generate

```bash
uvx copier copy --trust --defaults \
  --data project_name="<name>" --data project_slug="<slug>" \
  --data base_domain="<domain>" --data initial_workspace="<workspace>" \
  --data language_code="<lang>" --data time_zone="<tz>" \
  --data default_from_email="<email>" \
  gh:tripaulx/tripaulx-builder-init <directory>
```

`--trust` is required because the template ships executable scripts.
`.copier-answers.yml` records the answers; `copier update` needs that file later.

Without `--vcs-ref`, Copier uses the **latest git tag** of the template, so the
generated project matches the latest published SDK release (the template pins
`tripaulx-sdk` to that minor range). Pass `--vcs-ref v0.x.y` only when the user asks
for a specific version; `git ls-remote --tags https://github.com/tripaulx/tripaulx-builder-init`
lists them.

## 4. Set up and verify

Run these from the new directory:
1. `./start setup` creates `.env.local` with fresh keys (`SECRET_KEY`, `APP_FIELD_ENCRYPTION_KEY`, `APP_FILE_ENCRYPTION_KEY`, `APP_VAULT_MASTER_KEY`, `APP_PII_INDEX_PEPPER`) and the database. It then migrates the public schema, creates the public and first-workspace domains, and migrates every workspace.
2. If the user chose `path` or `both`, edit `.env.local` (and later production's
   environment, see `.env.prod.example`) as described in
   [docs/routing.md](https://github.com/tripaulx/tripaulx-builder-init/blob/main/docs/routing.md):
   - `APP_WORKSPACE_ROUTING=path` (or `both`);
   - `APP_HOST`: the hostname of path-routed workspaces; empty means `APP_BASE_DOMAIN`;
   - `APP_WORKSPACE_PATH_PREFIX`: the path segment, `w` by default.

   Then run `./start setup` again; it is idempotent. In `path` mode a new workspace
   gets no `Domain` row, and the one the first run created is simply not used.
   For the apex setup, run the **first** `./start setup` with the variables exported
   instead (the process environment wins over `.env.local`), so the public schema
   never claims the apex, then write the same values into `.env.local`:

   ```bash
   APP_BASE_DOMAIN=platform.<slug-with-dashes>.localhost APP_WORKSPACE_ROUTING=both \
     APP_BOOTSTRAP_DOMAINS=<slug-with-dashes>.localhost ./start setup
   ```

   In production: `APP_BASE_DOMAIN=platform.<domain>`, `APP_WORKSPACE_ROUTING=both`,
   `APP_BOOTSTRAP_DOMAINS=<domain>,www.<domain>`. `manage.py check` reports
   `tripaulx.E006`/`W004` when the combination is wrong.
3. `./start test` runs the test-suite; it must pass.

Claude's shell is not a terminal, so `./start setup` skips the owner prompt and
prints `no terminal: ... run ./start admin`. Step 5 creates the owner instead.

If a step fails, read the output and fix the cause. Do not skip the step. Common
causes:
- PostgreSQL is not running;
- the `DB_USER` role exists with another password;
- a stale `.env.local`.

## 5. The first workspace's owner (onboarding)

Every workspace needs an owner to sign in. Ask the user for:
- **full name**;
- **e-mail**, which is the login (there is no separate username).

Then show the password rules. They are the project's `AUTH_PASSWORD_VALIDATORS`, so
read them with:

```bash
uv run python manage.py shell -c "from tripaulx.accounts.services.identity import password_rules; print(*password_rules(), sep='\n')"
```

By default: at least 8 characters, not too similar to the name or e-mail, not a
common password, not entirely numeric.

Prefer that **the user types the password in their own terminal**, so it never goes
through the conversation:

```bash
./start admin --email "<email>" --full-name "<full name>"
```

It asks for the password twice, hidden, re-asks when a rule fails, and creates the
owner with a verified e-mail and Django admin access. In Claude Code the user can run
it with `!` only if their shell is interactive; otherwise they use a normal terminal.

Only if the user explicitly wants to type the password in the chat:
- ask for the password and its confirmation;
- compare them;
- pipe the password through stdin, never on the command line, and never write it to a file or repeat it back:

```bash
printf '%s\n' '<password>' | ./start admin --email "<email>" --full-name "<full name>" --password-stdin
```

If the command reports a rule violation, relay the message and ask again.

## 6. Version control

Ask before running git. If the user agrees:

```bash
git init -b main && git add -A && git commit -m "chore: start project from tripaulx-builder-init"
```

`.env.local` is already gitignored. Never commit it.

## 7. Hand over

Tell the user, briefly:
- **Run it:** `./start` serves on :8000, at:
  - public: `http://<slug-with-dashes>.localhost:8000/admin/`;
  - first workspace, subdomain mode: `http://<workspace>.<slug-with-dashes>.localhost:8000/admin/`;
  - first workspace, path mode: `http://<APP_HOST or slug-with-dashes.localhost>:8000/w/<id>/admin/`, where `GET /api/auth/workspaces/<workspace>/` on the public host answers the `workspace_id`.
- **More administrators:** `./start admin`, with `--role admin|member` and `--no-superuser` available.
- **API:** auth at `/api/auth/` (sign-up only on the public domain), members at `/api/workspace/`, AI at `/api/v1/ai/`, legal at `/api/v1/legal/` and `/api/legal/public/`, backlog of requests at `/api/v1/backlog/` (its page is a pair of web components; while `DEBUG` is on, try them at `/backlog/` on a workspace).
- **Central login** (on by default, `APP_CENTRAL_LOGIN_ENABLED`): one login at `/api/central/` on the public host lists every workspace where the person proved their e-mail and enters one through a single-use pass; from SDK 0.8 a passkey also signs in there. Front ends on another origin go in `APP_CENTRAL_ORIGINS`; browser front ends can turn on `APP_REFRESH_COOKIE` and `APP_CENTRAL_SESSION_COOKIE`. `APP_SUPPORT_EMAIL` opens an audited entry for platform staff.
- **Partners:** `uv run python manage.py make_partner --schema <workspace>` lets a workspace create client workspaces at `/api/partner/` and give its members personal seats in them. `manage.py create_partner --name N --owner-email e --owner-name n` (or `api/platform/partners/`, platform staff) creates a new partner and invites its owner in one step.
- **Vault:** `APP_VAULT_MASTER_KEY` wraps each workspace's data key (`tripaulx.vault`: `EncryptedTextField`, blind indexes, `rotate_workspace_key`). `./start setup` generated it; back it up, because losing it loses every vault-encrypted value.
- **Personal data:** e-mails, names, tax ids, IPs and user agents are encrypted at rest (`tripaulx.vault.pii`) and found through blind indexes; `APP_PII_INDEX_PEPPER` indexes the public schema. Lookups on personal fields are exact only; `purge_personal_data` applies the retention (schedule it daily). See the SDK's `docs/privacy.md`.
- **Conventions:** the generated `CLAUDE.md` holds the code standards; follow it when writing the business apps:
  - English code with pt-BR translations;
  - files of about 150 lines (300 at most);
  - business logic in `services/`;
  - new apps in `PROJECT_TENANT_APPS`.
- **Deploy:** read `docs/deployment.md` (CapRover). Subdomain and `both` modes need the wildcard DNS record and certificate it describes; **path mode needs neither**, only `APP_HOST` pointing at the web app. Production needs `SECRET_KEY`, `APP_FIELD_ENCRYPTION_KEY`, `APP_VAULT_MASTER_KEY` and `APP_PII_INDEX_PEPPER` (`prod.py` refuses to start without them), on both the web and the worker app.
- **Updates later:** use the `update-project` skill of this plugin.

See [reference.md](reference.md) for the generated layout and the environment
variables.
