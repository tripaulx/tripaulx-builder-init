# Front end de navegador

Inglês: [../frontend.md](../frontend.md)

O front end fica em `static_src/` (React, TypeScript e Tailwind, compilados
pelo Vite) e nunca é publicado como código-fonte: o `vite build` grava os
arquivos com hash em `static_build/assets/` (servidos em `/static/app/assets/`)
e o manifest em `static_build/.vite/`, que o Django lê e nunca publica. O build
de produção não tem source maps. Os guias do SDK vão além: `docs/frontend.md` e
`docs/site.md` do repositório tripaulx-builder-init.

## 1. Páginas com ilhas (o site público)

As páginas são templates Django que estendem `templates/site/base.html`; o
React assume as partes que precisam de interação:

```django
{% extends "site/base.html" %}
{% load tripaulx_vite %}
{% block content %}
  {% vite_entry "src/islands/greeting.tsx" %}
  <div data-island="greeting" data-name="{{ name }}">{{ name }}</div>
{% endblock %}
```

- `./start setup` instala e compila uma vez (Node 22+); `./start front`
  recompila a cada save. Hot reload: `cd static_src && npm run dev` com
  `APP_VITE_DEV_SERVER=http://localhost:5173` no `.env.local`.
- Uma entrada por ilha ou módulo de página em `static_src/vite.config.ts`.
- Dados do servidor: atributos `data-*` ou `{{ data|json_script:"id" }}` e
  `readBootstrap("id")` (`static_src/src/lib/bootstrap.ts`).
- SEO, robots.txt, sitemaps, llms.txt, Markdown para agentes, a porta de
  pré-lançamento e os redirects do site antigo: `docs/site.md` do SDK.
- O `SECURE_CSP` (`config/settings/base_parts/security.py`) libera scripts da
  própria origem ou com o nonce da página; o `{% vite_entry %}` põe o nonce.
  Acrescente ali a origem de um analytics.

## 2. Uma single-page app com o kit web (opcional)

Para uma área de app servida ao lado da API, o kit web `@tripaulx/sdk-web`
(pasta `clients/web` do repositório dos builders) cuida do login central e das
sessões de workspace.

```bash
APP_WORKSPACE_ROUTING=path          # página e API na mesma origem (recomendado)
APP_HOST=app.example.com            # o hostname do app
APP_REFRESH_COOKIE=1                # refresh token num cookie HttpOnly
APP_CENTRAL_SESSION_COOKIE=1        # sessão central num cookie HttpOnly
APP_SPA_INDEX=static_build/index.html
```

Copie `clients/web/src` para `static_src/vendor/sdk-web/src`, acrescente a
página como entrada do Vite e crie o alias do kit:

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

const client = createTripaulxClient(); // mesma origem, workspaces em /w/<id>/

export function App() {
  return (
    <TripaulxProvider client={client}>
      <Login />
    </TripaulxProvider>
  );
}
```

Dentro de um workspace (`/w/<id>/...`), `useWorkspaceSession(id)` dá
`{status, me, session}`; chame a API com `session.json("/api/...")`, que põe o
token e o renova uma vez num 401. Decida por `error.code` (estável) e mostre
`error.detail` (traduzido pelo servidor). Todo caminho que não é a API, o admin
ou uma sonda responde o `index.html` com uma política estrita própria.

## 3. Build e deploy

Nada para compilar à mão: o estágio `frontend` do Dockerfile roda `npm ci` e
`npm run build`, e a imagem final recebe só o `static_build/` (sem
`static_src/`, sem `node_modules`). O `collectstatic` publica apenas
`static_build/assets`. Faça commit do `static_src/package-lock.json`; nunca do
`static_build/`. O `scripts/check.sh` checa os tipos do TypeScript antes do
`./deploy prod`.
