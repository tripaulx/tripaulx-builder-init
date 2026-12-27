<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/hero-en-dark.svg">
  <img alt="tripaulx builder init: the foundation of every tripaulx-builders project" src="docs/assets/readme/hero-en-light.svg" width="100%">
</picture>

<p align="center">
  <a href="README.pt-BR.md">Português</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#claude-code-plugin">Claude Code plugin</a> ·
  <a href="#how-it-fits-together">How it works</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

**tripaulx-builder-init** is the open-source base from which every tripaulx-builders
project starts. It has two parts:

- **[`sdk/`](sdk)** is **tripaulx-sdk**, a Python package of reusable Django apps;
- **[`template/`](template)** is a **[Copier](https://copier.readthedocs.io) template** that creates a new project wired to the SDK.

Each **workspace** gets its own PostgreSQL schema and is served by subdomain
(`<slug>.<your-domain>`), by path on one hostname (`app.<your-domain>/w/<id>/`) or
both. Projects are backend only (a DRF API and the Django admin) and deploy to
CapRover. The exceptions are the backlog page, shipped as web components that any
front end mounts, and **[`clients/web`](clients/web)**, a headless TypeScript kit
(`@tripaulx/sdk-web`) for the browser side of the central login and the workspace
sessions.

> [!NOTE]
> Releases are published on [PyPI](https://pypi.org/project/tripaulx-sdk/)
> (`uv add "tripaulx-sdk[storage,ai]"`) and tagged in this repository; what each one
> adds is in the [changelog](CHANGELOG.md). Every app below is implemented, tested
> (Python 3.12/3.13 × Django 6.0/6.1 × PostgreSQL 16/17) and translated to pt-BR.
> The template deploys to CapRover.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) and PostgreSQL 16+.

```bash
uvx copier copy --trust gh:tripaulx/tripaulx-builder-init my-project
cd my-project
./start            # .env.local, database, migrations, first workspace and its
                   # owner (full name, e-mail, password twice), then :8000
```

Then open `http://main.my-project.localhost:8000/admin/`. Any `*.localhost` name
resolves to your machine, so every workspace works locally with no hosts file.

- Without `--vcs-ref`, `copier copy` uses the **latest git tag**, so the generated
  project matches the latest published SDK release. Pass `--vcs-ref v0.x.y` to pin
  another one.
- Workspaces are served by subdomain by default. To serve them by path on one
  hostname, or both, set `APP_WORKSPACE_ROUTING` (`subdomain`, `path` or `both`),
  `APP_HOST` and `APP_WORKSPACE_PATH_PREFIX` in `.env.local` (see
  [routing](docs/routing.md)). Path mode needs no wildcard DNS or certificate.

## Claude Code plugin

Install the **tripaulx-builder** plugin and let Claude create or update projects for you:

```bash
claude plugin marketplace add tripaulx/tripaulx-builder-init
claude plugin install tripaulx-builder@tripaulx
```

Inside Claude Code you can also run `/plugin marketplace add tripaulx/tripaulx-builder-init`
and then `/plugin install tripaulx-builder@tripaulx`.

| Skill | What it does |
|---|---|
| `/tripaulx-builder:new-project [name]` | Checks prerequisites, asks for the answers, runs the Copier template, sets up the database and keys, runs the tests and hands over next steps. |
| `/tripaulx-builder:update-project [tag]` | `copier update` + `uv lock --upgrade-package tripaulx-sdk`, migrations and tests, with a summary of what changed. |

Claude also uses them on its own when you ask, for example, "start a new tripaulx project
called Acme".

## How it fits together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/architecture-en-dark.svg">
  <img alt="The repository holds the SDK and the template; copier copy creates your project; ./deploy prod ships it to CapRover" src="docs/assets/readme/architecture-en-light.svg" width="100%">
</picture>

- **What every project shares lives in the SDK.** A fix there reaches every project with `uv lock --upgrade-package tripaulx-sdk`.
- **What each project owns comes from the template.** That covers settings, the `User` model, scripts and CI. Template improvements arrive with `copier update`.
- **Your business logic lives only in your project's apps.** Nobody forks the SDK. Projects extend it through the `TRIPAULX` settings dict, registries, signals and overridable templates.

## How a request finds its workspace

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/request-flow-en-dark.svg">
  <img alt="acme.example.com goes through Cloudflare, CapRover and the tenant middleware, which sets the PostgreSQL search_path to the acme schema" src="docs/assets/readme/request-flow-en-light.svg" width="100%">
</picture>

1. The **subdomain is the workspace slug**. A wildcard DNS record and a Cloudflare Origin CA certificate cover `*.example.com`, so a new workspace needs no DNS or certificate change.
2. CapRover's nginx answers `server_name *.example.com` and forwards to the container.
3. `tripaulx.core.middleware.TenantMiddleware` answers `/healthz` and `/readyz` **before** any tenant lookup. Container probes use internal hosts that would never match a workspace.
4. django-tenants maps the host to a `Domain` and sets `search_path` to that workspace's schema. Every query is then isolated. **An unknown host gets a 404**, never the public site.

The picture shows the default, `subdomain` mode. With `WORKSPACE_ROUTING = "path"`
every workspace lives under `https://app.example.com/w/<id>/` on one hostname, so
there is no wildcard DNS record or certificate to manage; `both` serves a workspace
on its own domain when it has one and by path otherwise. The id in the path is an
opaque UUID, never the slug, and the same 404 answers for unknown, malformed and
inactive ids. See [routing](docs/routing.md).

## What's inside the SDK

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/sdk-apps-en-dark.svg">
  <img alt="The SDK apps: core, tenants, accounts, settings, mail, storage, ai, legal, backlog, notifications, central, partners, vault and site, with their status" src="docs/assets/readme/sdk-apps-en-light.svg" width="100%">
</picture>

| App | Django label | Ready | Responsibility |
|---|---|---|---|
| `tripaulx.core` | `tpsdk_core` | ✅ | `BaseModel` (UUID, audit timestamps, soft delete), tenant middleware, log redaction, test helpers |
| `tripaulx.tenants` | `tpsdk_tenants` | ✅ | `Workspace` and `Domain`, slug rules with reserved names, routing by subdomain, path or both, workspace lookup by slug, audit trail of each workspace, `bootstrap_workspace` |
| `tripaulx.accounts` | `tpsdk_accounts` | ✅ | Sign-up that creates a workspace, self-service accounts inside a workspace with profiles, 2FA (mandatory by default), TOTP, passkeys, recovery codes, trusted devices, members and invitations, schema-bound JWT |
| `tripaulx.settings` | n/a | ✅ | App lists, middleware, logging, hosts and `.env` loading for your settings |
| `tripaulx.mail` | `tpsdk_mail` | ✅ | Mailgun backend with an encrypted key, overridable e-mail templates, browser preview and test send |
| `tripaulx.storage` | `tpsdk_storage` | ✅ | S3-compatible storage, AES-GCM envelope encryption, per-workspace keys |
| `tripaulx.ai` | `tpsdk_ai` | ✅ | OpenAI and Anthropic, agents, skills, cost tracking and daily caps |
| `tripaulx.legal` | `tpsdk_legal` | ✅ | Governance documents, terms and privacy, sanitized Markdown |
| `tripaulx.backlog` | `tpsdk_backlog` | ✅ | Requests sent from any screen with an encrypted screen crop, a timeline for admins, signal-only e-mails, web components for the page |
| `tripaulx.notifications` | `tpsdk_notifications` | ✅ | What happened, for each person: in-app list, e-mail and push (FCM, APNs), kinds declared by the project, preferences per channel |
| `tripaulx.central` | `tpsdk_central` | ✅ | One login for people in several workspaces and the switch between them: e-mail code, workspaces where the e-mail is proven, single-use entry pass redeemed by the workspace itself, trusted browsers, audited platform staff entry; a passkey at the central login from 0.8 |
| `tripaulx.partners` | `tpsdk_partners` | ✅ | A workspace that creates and operates client workspaces, with personal seats that share the member's password and follow them |
| `tripaulx.vault` | `tpsdk_vault` | ✅ | A data key and a search pepper per workspace, wrapped by a master key; encrypted model field and blind indexes; rotation |
| `tripaulx.site` | `tpsdk_site` | ✅ | The public site: React islands built by Vite (sources never published), meta tags, JSON-LD, robots.txt, sitemaps, llms.txt, every page as Markdown for AI agents, a pre-launch gate and the old site's 301s |

## Accounts and 2-step verification

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/auth-flow-en-dark.svg">
  <img alt="Sign up creates the workspace, the e-mail is verified, every login asks for a second step, and the token only works in its own workspace" src="docs/assets/readme/auth-flow-en-light.svg" width="100%">
</picture>

- **Sign-up creates the workspace:** its schema, its address and its owner.
- **2-step verification is on for everyone by default.** `MFA_POLICY` can limit it to staff, owners and admins (`privileged`) or make it optional. The second step uses the authenticator app (TOTP) when the user turned it on, otherwise a 6-digit e-mail code. Recovery codes are the backup.
- **One workspace can also be a whole consumer product.** With `REGISTRATION_ENABLED`, visitors create their own account inside the workspace (`POST /api/auth/register/`), choosing one of the **profiles** you declare (for example buyer, owner, broker), each with its own required fields. Selling the same product white-label is then one more workspace.
- **Passkeys** (WebAuthn) sign in without a password. *Passkey-only* mode turns off password login while at least one passkey exists.
- **Tokens are bound to their workspace schema.** A token issued for `acme` is rejected by every other workspace.
- **Clients read `GET /api/auth/config/` first:** which flows are on, the profiles, the 2FA policy and whether e-mail is being delivered.
- **Sessions you can see and end.** Every sign-in, on the web or in an app, is a session with refresh-token rotation and reuse detection; signing a device out stops its access token at once, and changing the password signs the other devices out.
- **Native iOS/Android apps** get their own routes (`/api/native/v1/`, off by default): no cookies, browsers refused, an installation id on every request, tokens in the JSON body, and an OpenAPI schema for code generation. Optional extras: universal links and app links (`.well-known` files on every host), passkeys inside the apps, a minimum app version (`426 client_update_required`), sessions bound to a device key from the Secure Enclave or Android Keystore, and App Attest / Play Integrity checks on sign-in. See [mobile](docs/mobile.md).

Dependencies follow the latest security patches: the SDK requires Django 6.0.10+ or
6.1.3+ and django-tenants 4, and refuses older releases at install time.

## Many workspaces, one person

- **Central login and workspace switch** (`tripaulx.central`). One e-mail code lists every workspace where the person proved that address; each one is unlocked with the password of the account in it, and entering mints a single-use pass that the workspace itself redeems before issuing its own tokens. From 0.8 a passkey also signs in at the central login. It works in every routing mode. See [central](docs/central.md).
- **Web kit** (`clients/web`, `@tripaulx/sdk-web`). The browser half of the central login: a state machine for e-mail, code, workspace, unlock (password or passkey) and second factor, workspace sessions with the access token in memory and the refresh token in an HttpOnly cookie, single-flight refresh, and React 19 hooks. The SDK serves the built front end next to the API with a strict CSP (`tripaulx.core.spa`). See [front end](docs/frontend.md).
- **Public site for search and AI agents** (`tripaulx.site`). Django templates with React, TypeScript and Tailwind islands built by Vite from `static_src/`, the sources and source maps never published; `{% seo_head %}` and JSON-LD from the business's public facts; robots.txt that welcomes AI search and keeps training crawlers out; sitemaps with real dates and hreflang; llms.txt and llms-full.txt; every public page as Markdown on `Accept: text/markdown` or `.md`; Django's native CSP with nonces; a pre-launch gate; and a per-workspace 301 map for the old site, loaded from a CSV. See [site](docs/site.md).
- **Partners and seats** (`tripaulx.partners`). `manage.py make_partner --schema <slug>` lets a workspace create and operate client workspaces; platform staff create a new partner and invite its owner in one step with `manage.py create_partner` or `api/platform/partners/`. Its members get a personal **seat** in each client that shares their password and follows them: changing the password updates every seat, deactivating the member revokes them all. See [partners](docs/partners.md).
- **Audit trail.** Creating a workspace or a client, granting and revoking seats and platform staff entries are recorded, append-only, with the actor.
- **A vault per workspace** (`tripaulx.vault`). Each workspace has its own data key and search pepper, wrapped by `VAULT_MASTER_KEY` (required in production since 0.7). A value encrypted in one workspace never decrypts in another; keys rotate without losing old values. See [vault](docs/vault.md).
- **Personal data encrypted at rest** (`tripaulx.vault.pii`). E-mails, names, tax ids, birth dates, IPs, user agents and typed text are stored encrypted (the workspace key, or a platform key in the public schema) and found through blind indexes; the central login keeps only a global index of the address. API shapes do not change. Retention rules and `purge_personal_data` remove what is no longer needed, and log redaction keeps it out of logs. See [privacy](docs/privacy.md).

## Documentation

| Guide | English | Português |
|---|---|---|
| Accounts, 2FA and passkeys | [accounts](docs/accounts.md) | [contas](docs/pt-BR/accounts.md) |
| Encrypted storage | [storage](docs/storage.md) | [storage](docs/pt-BR/storage.md) |
| AI providers and agents | [ai](docs/ai.md) | [ia](docs/pt-BR/ai.md) |
| Legal and governance | [legal](docs/legal.md) | [legal](docs/pt-BR/legal.md) |
| Backlog of requests | [backlog](docs/backlog.md) | [backlog](docs/pt-BR/backlog.md) |
| Notification center | [notifications](docs/notifications.md) | [notificações](docs/pt-BR/notifications.md) |
| Workspace routing (subdomain, path or both) | [routing](docs/routing.md) | [routing](docs/pt-BR/routing.md) |
| Central login and workspace switch | [central](docs/central.md) | [central](docs/pt-BR/central.md) |
| Browser front end and the web kit | [frontend](docs/frontend.md) | [front end](docs/pt-BR/frontend.md) |
| Public site: SEO, AI agents, launch, old URLs | [site](docs/site.md) | [site](docs/pt-BR/site.md) |
| Native iOS/Android apps | [mobile](docs/mobile.md) | [mobile](docs/pt-BR/mobile.md) |
| Partners, client workspaces and seats | [partners](docs/partners.md) | [partners](docs/pt-BR/partners.md) |
| Vault: a key per workspace | [vault](docs/vault.md) | [vault](docs/pt-BR/vault.md) |
| Personal data: encryption, indexes, retention | [privacy](docs/privacy.md) | [privacidade](docs/pt-BR/privacy.md) |
| Deploy to CapRover | [deployment](docs/deployment.md) | [deploy](docs/pt-BR/deployment.md) |

## Roadmap

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/roadmap-en-dark.svg">
  <img alt="Roadmap: releases 0.1 to 0.8 done, the latest being a passkey at the central login" src="docs/assets/readme/roadmap-en-light.svg" width="100%">
</picture>

## Develop this repository

```bash
uv sync
cd sdk && uv run pytest              # SDK tests (needs local PostgreSQL)
cd .. && scripts/render_example.sh   # render template/ into example/ (gitignored)
cd example && ./start setup && ./start test
cd ../clients/web && npm ci && npm run check   # web kit: typecheck + tests
```

The diagrams above are generated in the tripaulx design system. To change one, edit
its copy in `scripts/readme_art/copy/*.toml` or its drawing in
`scripts/readme_art/diagrams/`, then run:

```bash
uv run --group docs python -m scripts.readme_art
```

Code standards are in [`CLAUDE.md`](CLAUDE.md). The contributing guide is in
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Maintainer

Created and maintained by **Flavio Almeida Paulino**
([f1@tripaulx.com](mailto:f1@tripaulx.com?subject=%5Btripaulx-builder-init%5D)).

## License

Code: [MIT](LICENSE). The diagrams embed the [Inter](https://rsms.me/inter/) typeface,
under the [SIL Open Font License](scripts/readme_art/fonts/OFL.txt). The tripaulx name
and logo are trademarks of Tripaulx and are not covered by the MIT license.

<br>
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.svg">
    <img alt="tripaulx" src="docs/assets/readme/logo-light.svg" height="28">
  </picture>
</p>
