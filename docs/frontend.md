# Browser front end and the web kit

A project is a backend, but most of them ship a browser front end. Three pieces
make that safe and short:

- server-rendered pages with React islands built by Vite from `static_src/`
  (`tripaulx.site`): what crawlers and AI agents read, with SEO built in (see
  [site](site.md));
- `tripaulx.core.spa` serves a built single-page app on the API's own origin,
  with a strict Content Security Policy;
- the web kit `@tripaulx/sdk-web` (folder [`clients/web`](../clients/web)) is
  the headless client of the central login and of the workspace sessions,
  with React hooks.

Portuguese version: [pt-BR/frontend.md](pt-BR/frontend.md).

## Pages with React islands (Vite, `static_src/`)

A generated project renders its public pages with Django templates and adds
React, TypeScript and Tailwind where a page needs interaction. The HTML comes
from the server, so search engines, link previews and agents read it whole.

| Folder | What | Published? |
|---|---|---|
| `static_src/` | TypeScript, React, Tailwind and `vite.config.ts` | never |
| `static_build/assets/` | hashed files of `vite build` | yes, at `/static/app/assets/` |
| `static_build/.vite/manifest.json` | entry -> hashed files, read by Django | never |

The sources never leave the project: only `static_build/assets` is in
`STATICFILES_DIRS`, production builds carry no source maps (a map holds the
original TypeScript), and the Docker image builds the front end in its own
stage and keeps only the output. System checks back it up: `tripaulx.W005`
when the manifest sits in a published folder, `tripaulx.E007` (`W006` with
DEBUG) when a `.map`, `.ts` or `.tsx` would be published.

In a template:

```django
{% load tripaulx_vite %}
{% vite_hmr %}                                    {# once, in the base template #}
{% vite_entry "src/styles/site.css" %}            {# a stylesheet entry: <link> #}
{% vite_entry "src/islands/listing.tsx" %}        {# CSS, preloads and the module #}
<div data-island="listing" data-id="{{ listing.pk }}">{{ listing.title }}</div>
{{ listing_data|json_script:"listing-data" }}
```

`{% vite_entry %}` emits the stylesheets of the entry and of every shared chunk
it imports, `modulepreload` links and the module script, each with the page's
CSP nonce. `vite_asset`, `vite_css` and `vite_preload` return the URLs for
pages that lay out the tags themselves. A missing entry renders nothing, so a
page works before the first build. Server data reaches an island through
`data-*` attributes or `json_script` (`readBootstrap()` in
`static_src/src/lib/bootstrap.ts`).

- `./start setup` installs the dependencies and builds once (Node 22+);
  `./start front` rebuilds on every save.
- Hot reload: `npm run dev` in `static_src/` plus
  `APP_VITE_DEV_SERVER=http://localhost:5173` in `.env.local`; the tags then
  point at the dev server (only while DEBUG is on).
- Add an entry per island or page module in `vite.config.ts` (`input`).
- `scripts/check.sh` type-checks the TypeScript before every deploy.
- The site's templates start from `templates/site/base.html`.

### Content Security Policy of the pages

`SECURE_CSP = content_security_policy()` (from `tripaulx.settings.csp`) sends
Django's native CSP on every response: scripts only from the origin or with the
request's nonce, inline styles allowed, no framing, no plugins. Django adds the
nonce to the header only on pages that used it. Add sources with
`content_security_policy({"script-src": ["https://www.googletagmanager.com"]})`;
`dev_server=` allows Vite's dev server in `local.py`. A view that needs another
policy uses `django.views.decorators.csp.csp_override`; the API docs do, with
`swagger_ui_policy()`, because Swagger UI loads from its CDN. The admin works
under the policy.

## Serving a built single-page app

Build the front end to static files (`index.html` plus hashed assets) and
point `SPA_INDEX` (`APP_SPA_INDEX` in a generated project) at the
`index.html`. The template already adds the catch-all, last, to both URLconfs:

```python
from tripaulx.core.spa import spa_urlpatterns

urlpatterns += spa_urlpatterns()
```

- Every path whose first segment is not excluded answers the page: `/login`,
  `/w/<id>/settings/team`, `/` on a workspace subdomain. The excluded
  segments are `SPA_EXCLUDE` (`api`, `i18n`, `static`, `media`, `healthz`,
  `readyz`, `__mail`, `__debug__`, `.well-known`) plus the admin prefix, so an unknown API
  path keeps its JSON 404.
- Only `GET` and `HEAD`; other methods answer 405.
- The page goes out with `Cache-Control: no-cache` (a new deploy shows at
  once) and `Content-Security-Policy`. It is re-read when the file changes.
- With `SPA_INDEX` empty, or the file missing, the catch-all answers 404, the
  same as having no route. That is the default.
- The assets are ordinary static files. Build them with a base under
  `STATIC_URL` (e.g. Vite `base: "/static/app/"`, which puts them in
  `dist/assets/`) and add **only the assets folder** to `STATICFILES_DIRS`
  (`("app/assets", <dist>/assets)`); WhiteNoise serves them. Never register
  the whole build folder: WhiteNoise answers before any view, so
  `/static/app/index.html` would go out without the Content-Security-Policy
  and could be framed. The system check `tripaulx.W001` warns when
  `SPA_INDEX` sits inside a `STATICFILES_DIRS` folder.

### The policy

`SPA_CSP` is a dict of directive to sources; `None` (the default) uses
`tripaulx.core.spa.DEFAULT_CSP`:

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self';
object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
```

Outside path mode the default `connect-src` also allows the workspace origins
(`https://*.example.com`), since each workspace's API is on its own
subdomain. Replace the whole dict to change it (for example to allow images of
the storage bucket), or set `{}` to send no header. Inline scripts are never
allowed by the default: the build must not inline any.

## The web kit

`clients/web` is plain TypeScript with React 19 as an optional peer. A project
vendors it (copies the folder) and imports it through an alias:

```ts
// vite.config.ts
resolve: { alias: { "@tripaulx/sdk-web": path.resolve(__dirname, "vendor/sdk-web/src") } }
// tsconfig.json
"paths": { "@tripaulx/sdk-web": ["vendor/sdk-web/src/index.ts"],
           "@tripaulx/sdk-web/*": ["vendor/sdk-web/src/*"] }
```

`@tripaulx/sdk-web/core` has no React; `@tripaulx/sdk-web` adds the hooks. The
kit's [README](../clients/web/README.md) lists the whole API.

### What the server must have on

| Option | Why |
|---|---|
| `REFRESH_COOKIE` (`APP_REFRESH_COOKIE=1`) | the refresh token lives in an HttpOnly cookie; the kit ignores one in a body |
| `CENTRAL_SESSION_COOKIE` (`APP_CENTRAL_SESSION_COOKIE=1`) | the central session survives a reload; without it the kit keeps it in memory and a reload starts over |
| `SPA_INDEX`, path mode | page and API on one origin: no CORS, the cookies reach the API |

`GET /api/auth/config/` tells the front end what is on
(`central_session_cookie`, `refresh_cookie`).

### The security model

- The access token of a workspace is kept in memory only, never in
  `localStorage`/`sessionStorage`, never in a URL, never logged.
- One workspace holds a token at a time: when another one signs in, the
  previous one is logged out (its refresh token revoked) and forgotten.
- A 401 triggers one refresh for every request that failed together; if the
  refresh is refused, the session signs out.
- The token is only sent to the workspace's own address; the entry pass only
  goes to that workspace's `enter_url`.
- Sign-out logs out every workspace this browser may hold a refresh cookie
  for (the active one and the ones unlocked in the central session, even
  after a reload), then ends the central session (`forget`).
- A session that was logged out (or dropped) never refreshes by itself again:
  a late 401 of a request sent before cannot bring it back.
- In cookie mode the trusted-browser token is in its own HttpOnly cookie, so
  no token at all is readable by the page.
- In cookie mode the entry pass is bound to the browser that asked for it (an
  HttpOnly nonce cookie, see [central](central.md#the-pass-is-bound-to-the-browser)):
  a script that grabs a pass cannot redeem it anywhere else. The kit needs
  nothing for it.
- The web kit is for browsers. Native iOS/Android apps use their own routes
  (`/api/native/v1/`), without cookies: see [mobile](mobile.md). Hybrid apps
  (WebViews, Capacitor) are browsers and use the web kit.
- When the open workspace session ends (refresh refused, logged out), the
  central login leaves `done` and goes back to `workspaces`.

### Errors

The kit throws `TripaulxApiError {status, code, detail, retryAfter, fields}`.
Screens branch on `code` (see [central](central.md#errors) and
[accounts](accounts.md#errors)) and show `detail`, already translated by the
server. Lockouts (`429`/`423`) carry `retryAfter`; the login state turns it
into `lockedUntil`. `fields` reads the server's `fields` map, so a form field
named `code` keeps its messages.
