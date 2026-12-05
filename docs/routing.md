# Workspace routing: subdomain, path or both

Every request runs inside one workspace schema or on the public schema.
`WORKSPACE_ROUTING` decides how the request says which one.

Portuguese version: [pt-BR/routing.md](pt-BR/routing.md).

| Mode | Address of a workspace | Needs |
|---|---|---|
| `subdomain` (default) | `https://acme.example.com/` | wildcard DNS and certificate |
| `path` | `https://app.example.com/w/<id>/` | one hostname |
| `both` | its own domain when it has one, the path otherwise | both of the above |

```python
TRIPAULX = {
    "BASE_DOMAIN": "example.com",
    "WORKSPACE_ROUTING": "path",  # "subdomain" | "path" | "both"
    "WORKSPACE_PATH_PREFIX": "w",
    "APP_HOST": "app.example.com",  # empty: BASE_DOMAIN
}
```

In a generated project these are the `APP_WORKSPACE_ROUTING`,
`APP_WORKSPACE_PATH_PREFIX` and `APP_HOST` environment variables.

## Path mode

- The id in the path is `Workspace.public_id`, a UUID created with the
  workspace. It does not show the slug and it is **not a credential**: a
  request still needs a token issued by that workspace.
- Everything of the workspace lives under the prefix: `/w/<id>/api/auth/login/`,
  `/w/<id>/api/workspace/members/` and so on. Paths outside the prefix are the
  public schema (signup, lookup, legal pages).
- The tenant URLconf is not changed. The middleware mounts it under the prefix,
  so `reverse()` and `request.build_absolute_uri()` return prefixed URLs.
- An unknown id, a malformed id and an inactive workspace get the same 404, so
  the address cannot be used to find out which workspaces exist. Only the
  canonical form of the UUID (lowercase, with hyphens) is accepted.
- A new workspace gets no `Domain` row. `ALLOWED_HOSTS` is what limits the
  hostnames; add `APP_HOST` to it when it is not under `BASE_DOMAIN`.

## Both modes at once

A workspace with a domain answers there, and every workspace answers by path
on the hostnames of the public schema. The prefix is **only read on a public
hostname**: on `acme.example.com`, `/w/<id>/` is an ordinary path of Acme (a
404), so one workspace's address never reaches another.

## One workspace on the apex or on its own domain

A product with a single workspace (a marketplace, say) can serve it on the
apex, `example.com`, with no subdomain and no path. The public schema always
serves `BASE_DOMAIN` and `www.<BASE_DOMAIN>`, so it moves to another host, and
`BOOTSTRAP_DOMAINS` gives the workspace its fixed hostnames:

```python
TRIPAULX = {
    "BASE_DOMAIN": "platform.example.com",  # the public schema
    "WORKSPACE_ROUTING": "both",
    "BOOTSTRAP_WORKSPACE": "acme",
    "BOOTSTRAP_DOMAINS": ("example.com", "www.example.com"),  # first: primary
}
```

- `bootstrap_workspace` (run by `./start setup` and on every deploy) points
  these hostnames at `BOOTSTRAP_WORKSPACE` instead of `<slug>.<BASE_DOMAIN>`,
  and makes the first one primary again on every run.
- `both` mode is what makes `workspace_url()` (links in e-mails, the central
  login) use the primary domain. Other workspaces, if any appear later, keep
  `<slug>.<BASE_DOMAIN>` or the path.
- No wildcard DNS or certificate is needed: only the listed hostnames and the
  public host. Add the listed hostnames to `ALLOWED_HOSTS` when they are not
  under `BASE_DOMAIN` (a generated project does it from
  `APP_BOOTSTRAP_DOMAINS`).
- System checks: `tripaulx.E006` when a listed hostname is also served by the
  public schema; `tripaulx.W004` when the setting cannot take effect (no
  `BOOTSTRAP_WORKSPACE`, or `subdomain`/`path` mode).
- The central login cannot bind its entry pass to a browser on another
  hostname (see `tripaulx.central.services.pass_binding`); the pass still
  redeems once, as before.

## Building the address of a workspace

Do not build hostnames by hand. Ask for the address:

```python
from tripaulx.tenants.services.domains import workspace_url

url = workspace_url(request, workspace)  # no trailing slash
api = f"{url}/api"
```

`GET /api/auth/config/` gives clients `workspace_routing` and
`workspace_url_template` (`{subdomain}` or `{id}` as the placeholder). Signup
and `GET /api/auth/workspaces/<slug>/` answer with `workspace_id`,
`workspace_url` and `api_url`.

## What does not change with the mode

- Tokens are bound to the schema that issued them
  (`tripaulx.accounts.services.tokens`). A token of one workspace is refused
  under the path of another before any query runs.
- Health probes and static files are answered before any workspace lookup.

## What changes for the browser

With subdomains each workspace is its own origin, so the browser keeps its
cookies and storage apart from the others. With one hostname there is a single
origin for all of them. A front end on path mode should therefore:

- keep the refresh token out of reach of scripts (`REFRESH_COOKIE`, see
  [accounts](accounts.md#refresh-token-in-a-cookie));
- hold the access token of one workspace at a time, in memory;
- ship a strict Content Security Policy.

The web kit `@tripaulx/sdk-web` does the first two, and `tripaulx.core.spa`
serves the built front end on the API's own origin with a strict policy
([front end](frontend.md)).

## Native apps

Native iOS/Android apps ([mobile](mobile.md)) use the same addresses with
`/api/native/v1/` after them. Nothing in the routing changes for them:

| What | Address |
|---|---|
| Sign in to a workspace, refresh, sign out, sessions, redeem a central pass | `<workspace>/api/native/v1/auth/...`: `https://acme.example.com/api/native/v1/auth/` by subdomain, `https://app.example.com/w/<id>/api/native/v1/auth/` by path, either one in `both` mode |
| Central login | `https://<app host>/api/native/v1/central/...` (a hostname of the public schema) |
| Platform staff | `https://<app host>/api/native/v1/auth/...` |
| Every other API (`/api/auth/me/`, `/api/v1/...`) | `<workspace>/api/...`, with the access token, as on the web |

The app never builds a workspace address: it takes `url` of a workspace in the
central login, `enter_url` of a pass, `workspace_url` of a lookup or the
`workspace_url_template` of `GET /api/auth/config/`, and keeps it with the
session. Pagination `next` links already carry `/w/<id>/` in path mode.

Native routes use no cookies and hold the tokens of one session each, so the
single origin of path mode (above) is no concern for them; tokens stay bound to
the schema that issued them.
