# Generated project reference

## Layout

| Path | What |
|---|---|
| `config/settings/base_parts/` | Settings chunks. `base.py` only re-exports them; edit a chunk, never `base.py`. |
| `config/settings/base_parts/apps.py` | `PROJECT_SHARED_APPS` / `PROJECT_TENANT_APPS`: put new business apps here. |
| `config/settings/base_parts/tripaulx.py` | The `TRIPAULX` options dict, fed by the `APP_*` environment variables. |
| `config/settings/{local,prod,test}.py` | Per-environment settings. `prod.py` fails fast on unsafe configuration. |
| `config/urls.py` / `urls_public.py` | Workspace routes / public-schema (apex domain) routes. |
| `users/` | The concrete `User` (inherits `tripaulx.accounts.models.AbstractTripaulxUser`). |
| `legal/` | Project overrides of the legal documents (see its README). |
| `tests/` | pytest + factory_boy. Use `tripaulx.core.testing.TenantTestCase` / `TenantAPITestCase`. |
| `start`, `pg` | Local setup (also installs and builds the front end), dev server, tests, `./start front`; local PostgreSQL helper. |
| `static_src/` | The public site's front end: React, TypeScript and Tailwind built by Vite into `static_build/` (never committed, never published as source). |
| `templates/site/` | Base and example pages of the public site (`tripaulx.site`: SEO, Markdown for agents, gate, redirects). |
| `Dockerfile`, `entrypoint.sh`, `healthcheck.sh`, `captain-definition` | One image (a Node stage builds `static_src/`), `APP_ROLE=web` (gunicorn) or `worker` (`db_worker`). |
| `deploy`, `scripts/caprover-deploy.sh` | `./deploy prod [web\|worker\|all]`. |
| `docs/deployment.md` | Step-by-step CapRover guide (en; pt-BR in `docs/pt-BR/`). |

## Key environment variables

| Variable | Meaning |
|---|---|
| `SECRET_KEY` | Django secret (required in production). |
| `APP_BASE_DOMAIN` | Apex domain; in subdomain mode workspaces live at `<slug>.<APP_BASE_DOMAIN>`. |
| `APP_WORKSPACE_ROUTING` | `subdomain` (default), `path` (`<APP_HOST>/w/<id>/` on one hostname) or `both`. See `docs/routing.md`. |
| `APP_HOST` / `APP_WORKSPACE_PATH_PREFIX` | Hostname of path-routed workspaces (empty: `APP_BASE_DOMAIN`) / the path segment (`w`). |
| `APP_FIELD_ENCRYPTION_KEY` | Fernet key for encrypted fields (API keys, TOTP secrets). Required in production. |
| `APP_VAULT_MASTER_KEY` | Master key that wraps the key of each workspace (`tripaulx.vault`). Required in production since 0.7; back it up. `APP_VAULT_PREVIOUS_MASTER_KEYS` holds former ones during a change. |
| `APP_PII_INDEX_PEPPER` | Global pepper of the blind indexes of personal data in the public schema (central login, seats, audit). Required in production; back it up. `APP_PII_PREVIOUS_INDEX_PEPPERS` holds former ones during a rotation (`reindex_personal_data --global`). See the SDK's `docs/privacy.md`. |
| `APP_PII_TAX_ID_VALIDATORS` | Extra checks of the user's tax id, comma-separated (e.g. `tripaulx.vault.pii.validators.br_cpf`). |
| `APP_FILE_ENCRYPTION_KEY` | Master key for file encryption. Back it up: losing it loses every encrypted file. |
| `APP_SIGNUP_ENABLED` | Public sign-up that creates workspaces (on by default). |
| `APP_CENTRAL_LOGIN_ENABLED` / `APP_CENTRAL_ORIGINS` | Central login and workspace switch (on by default) / front-end origins allowed to redeem an entry pass. |
| `APP_REFRESH_COOKIE` / `APP_CENTRAL_SESSION_COOKIE` | Keep the refresh token / central session in `HttpOnly` cookies (browser front ends; off by default). |
| `APP_WEBAUTHN_RP_ID` / `APP_WEBAUTHN_ORIGINS` | Passkey RP ID (empty: each workspace's host) / extra accepted origins. Subdomain mode: set the parent domain **before** anyone registers a passkey, so passkeys also work at the central login; pinning it later invalidates existing passkeys. A central front end on another origin goes in `APP_WEBAUTHN_ORIGINS`. |
| `APP_SUPPORT_EMAIL` / `APP_SUPPORT_AUTOCREATE` | Audited entry of platform staff through that support account in each workspace (empty: off). |
| `APP_S3_*` | S3-compatible storage; off until both access keys are set. |
| `APP_AI_*` | AI limits and base prompt. Provider keys are stored per workspace through the API, never in env. |
| `APP_LEGAL_*` | Placeholders of the legal documents (company, DPO, jurisdiction...). |
| `MAIL_*` | SMTP fallback until Mailgun is configured in the public admin. |
| `DJANGO_TASKS_BACKEND` | `immediate` (default) or `database` (with the worker app). |

The full list is in `.env.example` (local) and `.env.prod.example` (production).

## SDK apps

`tripaulx.core`, `tripaulx.tenants`, `tripaulx.accounts`, `tripaulx.mail`,
`tripaulx.storage`, `tripaulx.ai` (+ `tripaulx.ai.catalog`), `tripaulx.legal`,
`tripaulx.backlog`, `tripaulx.notifications`, `tripaulx.central` (central login and switch), `tripaulx.partners`
(client workspaces and seats; `manage.py make_partner`) and `tripaulx.vault` (a key per
workspace).
Their Django labels are `tpsdk_*`. The guides are in the repository's `docs/` folder:
https://github.com/tripaulx/tripaulx-builder-init/tree/main/docs
