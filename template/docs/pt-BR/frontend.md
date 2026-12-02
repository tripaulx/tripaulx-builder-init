# Front end de navegador

O backend serve um app de página única compilado ao lado da API, e o front end
fala com a API pelo kit web `@tripaulx/sdk-web` (pasta `clients/web` do
repositório tripaulx-builder-init). O kit e as regras do servidor estão
documentados lá (`docs/frontend.md`); esta página é a receita para este
projeto.

## 1. Configuração do servidor

```bash
APP_WORKSPACE_ROUTING=path          # página e API na mesma origem (recomendado)
APP_HOST=app.example.com            # o hostname do app
APP_REFRESH_COOKIE=1                # refresh token num cookie HttpOnly
APP_CENTRAL_SESSION_COOKIE=1        # sessão central num cookie HttpOnly
APP_SPA_INDEX=frontend/dist/index.html
```

O modo subdomínio também funciona: passe ao kit a `url` de cada workspace (da
lista central), inclua a origem do front end em `CORS_ALLOWED_ORIGINS`,
`APP_CENTRAL_ORIGINS` e `APP_WEBAUTHN_ORIGINS`, e fixe `APP_WEBAUTHN_RP_ID`
antes que alguém cadastre uma passkey.

## 2. Copiar o kit

Copie `clients/web/src` do repositório do builders para
`frontend/vendor/sdk-web/src` e crie o alias:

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

## 3. Usar

```tsx
import { TripaulxProvider, createTripaulxClient, useCentralLogin } from "@tripaulx/sdk-web";

const client = createTripaulxClient(); // mesma origem, workspaces em /w/<id>/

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

Dentro de um workspace (`/w/<id>/...`), `useWorkspaceSession(id)` devolve
`{status, me, session}`; chame a API com `session.json("/api/...")`, que põe o
token e o renova uma vez num 401. `useSwitchWorkspace()` leva a outro
workspace do login central.

Decida pelo `error.code` (estável) e mostre o `error.detail` (traduzido pelo
servidor). Falhas de passkey chegam como tipos em `passkeyError`: o texto é
do app.

## 4. Build e deploy

A imagem não tem Node: compile antes do `./deploy prod`, para que
`frontend/dist` esteja na árvore enviada.

```bash
cd frontend && npm ci && npm run build
```

`config/settings/base_parts/storage.py` inclui só `frontend/dist/assets` nos
arquivos estáticos, em `/static/app/assets/`, quando a pasta existe (nunca o
`dist` inteiro: o `index.html` só pode sair pela rota coringa, com a sua
Content-Security-Policy); o `collectstatic` da imagem o recolhe. Todo outro caminho que não seja a API, o admin ou um probe responde
o `index.html` com uma Content-Security-Policy estrita.
