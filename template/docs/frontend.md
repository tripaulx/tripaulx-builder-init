# Browser front end

Portuguese: [pt-BR/frontend.md](pt-BR/frontend.md)

The front end lives in `static_src/` (React, TypeScript and Tailwind, built by
Vite) and never ships as source: `vite build` writes hashed files to
`static_build/assets/` (served at `/static/app/assets/`) and its manifest to
`static_build/.vite/`, which Django reads and never publishes. Production
builds have no source maps. The SDK's guides go deeper: `docs/frontend.md` and
`docs/site.md` of the tripaulx-builder-init repository.

## 1. Pages with islands (the public site)

Pages are Django templates that extend `templates/site/base.html`; React takes
over the parts that need interaction:

```django
{% extends "site/base.html" %}
{% load tripaulx_vite %}
{% block content %}
  {% vite_entry "src/islands/greeting.tsx" %}
  <div data-island="greeting" data-name="{{ name }}">{{ name }}</div>
{% endblock %}
```

- `./start setup` installs and builds once (Node 22+); `./start front`
  rebuilds on every save. Hot reload: `cd static_src && npm run dev` with
  `APP_VITE_DEV_SERVER=http://localhost:5173` in `.env.local`.
- One entry per island or page module in `static_src/vite.config.ts`.
- Server data: `data-*` attributes or `{{ data|json_script:"id" }}` and
  `readBootstrap("id")` (`static_src/src/lib/bootstrap.ts`).
- SEO, robots.txt, sitemaps, llms.txt, Markdown for agents, the pre-launch gate
  and the old site's redirects: `docs/site.md` of the SDK.
- `SECURE_CSP` (`config/settings/base_parts/security.py`) allows scripts from
  this origin or with the page's nonce; `{% vite_entry %}` adds the nonce. Add
  an analytics origin there.

## 2. A single-page app with the web kit (optional)

For an app area served next to the API, the web kit `@tripaulx/sdk-web`
(folder `clients/web` of the builders repository) handles the central login
and workspace sessions.

```bash
APP_WORKSPACE_ROUTING=path          # page and API on one origin (recommended)
APP_HOST=app.example.com            # the hostname of the app
APP_REFRESH_COOKIE=1                # refresh token in an HttpOnly cookie
APP_CENTRAL_SESSION_COOKIE=1        # central session in an HttpOnly cookie
APP_SPA_INDEX=static_build/index.html
```

Copy `clients/web/src` into `static_src/vendor/sdk-web/src`, add the page as a
Vite entry and alias the kit:

```ts
// static_src/vite.config.ts
resolve: { alias: {
  "@": resolve(import.meta.dirname, "src"),
  "@tripaulx/sdk-web": resolve(import.meta.dirname, "vendor/sdk-web/src"),
} },
// build.rollupOptions.input
app: resolve(import.meta.dirname, "index.html"),
```

```tsx
import { TripaulxProvider, createTripaulxClient, useCentralLogin } from "@tripaulx/sdk-web";

const client = createTripaulxClient(); // same origin, workspaces under /w/<id>/

export function App() {
  return (
    <TripaulxProvider client={client}>
      <Login />
    </TripaulxProvider>
  );
}
```

Inside a workspace (`/w/<id>/...`), `useWorkspaceSession(id)` gives
`{status, me, session}`; call the API with `session.json("/api/...")`, which
adds the token and refreshes it once on a 401. Branch on `error.code` (stable)
and show `error.detail` (translated by the server). Every path that is not the
API, the admin or a probe answers `index.html` with its own strict policy.

## 3. Build and deploy

Nothing to build by hand: the Dockerfile's `frontend` stage runs `npm ci` and
`npm run build`, and the final image receives only `static_build/` (no
`static_src/`, no `node_modules`). `collectstatic` publishes
`static_build/assets` alone. Commit `static_src/package-lock.json`; never
commit `static_build/`. `scripts/check.sh` type-checks the TypeScript before
`./deploy prod`.
