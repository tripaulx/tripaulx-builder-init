# Browser front end

The backend serves a built single-page app next to its API, and the front end
talks to the API through the web kit `@tripaulx/sdk-web` (folder `clients/web`
of the tripaulx-builder-init repository). The kit and the server rules are
documented there (`docs/frontend.md`); this page is the recipe for this
project.

## 1. Server settings

```bash
APP_WORKSPACE_ROUTING=path          # page and API on one origin (recommended)
APP_HOST=app.example.com            # the hostname of the app
APP_REFRESH_COOKIE=1                # refresh token in an HttpOnly cookie
APP_CENTRAL_SESSION_COOKIE=1        # central session in an HttpOnly cookie
APP_SPA_INDEX=frontend/dist/index.html
```

Subdomain mode works too: pass each workspace's `url` (from the central list)
to the kit, list the front-end origin in `CORS_ALLOWED_ORIGINS`,
`APP_CENTRAL_ORIGINS` and `APP_WEBAUTHN_ORIGINS`, and pin
`APP_WEBAUTHN_RP_ID` before anyone registers a passkey.

## 2. Vendor the kit

Copy `clients/web/src` of the builders repository into
`frontend/vendor/sdk-web/src`, then alias it:

```ts
// frontend/vite.config.ts
export default defineConfig({
  base: "/static/app/",
  build: { outDir: "dist", emptyOutDir: true },
  resolve: { alias: { "@tripaulx/sdk-web": path.resolve(__dirname, "vendor/sdk-web/src") } },
});
```

```json
// frontend/tsconfig.json, compilerOptions
"paths": {
  "@tripaulx/sdk-web": ["./vendor/sdk-web/src/index.ts"],
  "@tripaulx/sdk-web/*": ["./vendor/sdk-web/src/*"]
}
```

## 3. Use it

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

function Login() {
  const login = useCentralLogin();
  if (login.step === "email") return <EmailForm onSubmit={login.actions.submitEmail} error={login.error} />;
  if (login.step === "code") return <CodeForm resendIn={login.resendIn} actions={login.actions} />;
  // workspaces, unlock, entering, mfa, done ...
}
```

Inside a workspace (`/w/<id>/...`), `useWorkspaceSession(id)` gives
`{status, me, session}`; call the API with `session.json("/api/...")`, which
adds the token and refreshes it once on a 401. `useSwitchWorkspace()` moves to
another workspace of the central login.

Branch on `error.code` (stable) and show `error.detail` (translated by the
server). Passkey failures come as `passkeyError` kinds: word them in the app.

## 4. Build and deploy

The image has no Node: build before `./deploy prod`, so `frontend/dist` is in
the tree that is sent.

```bash
cd frontend && npm ci && npm run build
```

`config/settings/base_parts/storage.py` adds only `frontend/dist/assets` to
the static files, under `/static/app/assets/`, when the folder exists (never
the whole `dist`: `index.html` must only be served by the catch-all, with its
Content-Security-Policy); `collectstatic` picks it up
in the image. Every other path that is not the API, the admin or a probe
answers `index.html` with a strict Content-Security-Policy.
