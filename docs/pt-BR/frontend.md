# Front end de navegador e o kit web

Um projeto é um backend, mas a maioria deles tem um front end de navegador.
Três peças deixam isso seguro e curto:

- páginas renderizadas no servidor com ilhas React compiladas pelo Vite a partir
  de `static_src/` (`tripaulx.site`): o que robôs e agentes de IA leem, com SEO
  embutido (ver [site](site.md));
- `tripaulx.core.spa` serve uma single-page app compilada na própria origem da
  API, com uma Content Security Policy estrita;
- o kit web `@tripaulx/sdk-web` (pasta [`clients/web`](../../clients/web)) é o
  cliente headless do login central e das sessões de workspace, com hooks de
  React.

Versão em inglês: [frontend.md](../frontend.md).

## Páginas com ilhas React (Vite, `static_src/`)

Um projeto gerado renderiza as páginas públicas com templates Django e põe
React, TypeScript e Tailwind onde a página precisa de interação. O HTML vem do
servidor, então buscadores, prévias de link e agentes o leem inteiro.

| Pasta | O quê | Publicada? |
|---|---|---|
| `static_src/` | TypeScript, React, Tailwind e `vite.config.ts` | nunca |
| `static_build/assets/` | arquivos com hash do `vite build` | sim, em `/static/app/assets/` |
| `static_build/.vite/manifest.json` | entrada -> arquivos com hash, lido pelo Django | nunca |

O código-fonte nunca sai do projeto: só `static_build/assets` está em
`STATICFILES_DIRS`, o build de produção não tem source maps (um map guarda o
TypeScript original) e a imagem Docker compila o front end num estágio próprio
e fica só com o resultado. Os system checks garantem: `tripaulx.W005` quando o
manifest está numa pasta publicada, `tripaulx.E007` (`W006` com DEBUG) quando
um `.map`, `.ts` ou `.tsx` seria publicado.

Num template:

```django
{% load tripaulx_vite %}
{% vite_hmr %}                                    {# uma vez, no template base #}
{% vite_entry "src/styles/site.css" %}            {# entrada de estilo: <link> #}
{% vite_entry "src/islands/listing.tsx" %}        {# CSS, preloads e o módulo #}
<div data-island="listing" data-id="{{ listing.pk }}">{{ listing.title }}</div>
{{ listing_data|json_script:"listing-data" }}
```

O `{% vite_entry %}` emite os estilos da entrada e de cada chunk compartilhado
que ela importa, os links de `modulepreload` e o script do módulo, cada um com
o nonce da CSP da página. `vite_asset`, `vite_css` e `vite_preload` devolvem as
URLs para páginas que montam as tags elas mesmas. Uma entrada que não existe
não renderiza nada, então a página funciona antes do primeiro build. Os dados
do servidor chegam à ilha por atributos `data-*` ou `json_script`
(`readBootstrap()` em `static_src/src/lib/bootstrap.ts`).

- `./start setup` instala as dependências e compila uma vez (Node 22+);
  `./start front` recompila a cada save.
- Hot reload: `npm run dev` em `static_src/` mais
  `APP_VITE_DEV_SERVER=http://localhost:5173` no `.env.local`; as tags passam a
  apontar para o servidor de desenvolvimento (só com DEBUG ligado).
- Acrescente uma entrada por ilha ou módulo de página no `vite.config.ts` (`input`).
- O `scripts/check.sh` checa os tipos do TypeScript antes de cada deploy.
- Os templates do site partem de `templates/site/base.html`.

### Content Security Policy das páginas

`SECURE_CSP = content_security_policy()` (de `tripaulx.settings.csp`) manda a
CSP nativa do Django em toda resposta: scripts só da origem ou com o nonce do
request, estilos inline permitidos, sem frames, sem plugins. O Django só põe o
nonce no header das páginas que o usaram. Acrescente origens com
`content_security_policy({"script-src": ["https://www.googletagmanager.com"]})`;
`dev_server=` libera o servidor do Vite no `local.py`. Uma view que precisa de
outra política usa `django.views.decorators.csp.csp_override`; a documentação
da API usa, com `swagger_ui_policy()`, porque o Swagger UI carrega do CDN. O
admin funciona com a política.

## Servir uma single-page app compilada

Compile o front end em arquivos estáticos (`index.html` e os assets com hash)
e aponte `SPA_INDEX` (`APP_SPA_INDEX` num projeto gerado) para o
`index.html`. O template já acrescenta a rota coringa, por último, aos dois
URLconfs:

```python
from tripaulx.core.spa import spa_urlpatterns

urlpatterns += spa_urlpatterns()
```

- Todo caminho cujo primeiro segmento não esteja excluído responde a página:
  `/login`, `/w/<id>/settings/team`, `/` no subdomínio de um workspace. Os
  segmentos excluídos são `SPA_EXCLUDE` (`api`, `i18n`, `static`, `media`,
  `healthz`, `readyz`, `__mail`, `__debug__`, `.well-known`) mais o prefixo do admin, então
  um caminho desconhecido da API continua com o 404 em JSON.
- Só `GET` e `HEAD`; os outros métodos respondem 405.
- A página sai com `Cache-Control: no-cache` (um deploy novo aparece na hora)
  e `Content-Security-Policy`. Ela é relida quando o arquivo muda.
- Com `SPA_INDEX` vazio, ou o arquivo ausente, a rota coringa responde 404,
  como se a rota não existisse. Esse é o padrão.
- Os assets são arquivos estáticos comuns. Compile-os com uma base dentro de
  `STATIC_URL` (por exemplo `base: "/static/app/"` no Vite, que os põe em
  `dist/assets/`) e inclua **só a pasta de assets** em `STATICFILES_DIRS`
  (`("app/assets", <dist>/assets)`); o WhiteNoise os serve. Nunca registre a
  pasta inteira do build: o WhiteNoise responde antes de qualquer view, então
  `/static/app/index.html` sairia sem a Content-Security-Policy e poderia ser
  emoldurado. O system check `tripaulx.W001` avisa quando `SPA_INDEX` fica
  dentro de uma pasta de `STATICFILES_DIRS`.

### A política

`SPA_CSP` é um dict de diretiva para fontes; `None` (o padrão) usa
`tripaulx.core.spa.DEFAULT_CSP`:

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self';
object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
```

Fora do modo caminho, o `connect-src` padrão também libera as origens dos
workspaces (`https://*.example.com`), já que a API de cada workspace fica no
próprio subdomínio. Troque o dict inteiro para mudar a política (por exemplo,
para liberar imagens do bucket), ou use `{}` para não mandar o cabeçalho. O
padrão nunca libera script inline: o build não pode embutir nenhum.

## O kit web

`clients/web` é TypeScript puro, com React 19 como peer opcional. O projeto
copia a pasta (vendor) e importa por um alias:

```ts
// vite.config.ts
resolve: { alias: { "@tripaulx/sdk-web": path.resolve(__dirname, "vendor/sdk-web/src") } }
// tsconfig.json
"paths": { "@tripaulx/sdk-web": ["vendor/sdk-web/src/index.ts"],
           "@tripaulx/sdk-web/*": ["vendor/sdk-web/src/*"] }
```

`@tripaulx/sdk-web/core` não tem React; `@tripaulx/sdk-web` acrescenta os
hooks. O [README](../../clients/web/README.md) do kit lista a API inteira.

### O que precisa estar ligado no servidor

| Opção | Por quê |
|---|---|
| `REFRESH_COOKIE` (`APP_REFRESH_COOKIE=1`) | o refresh token vive num cookie HttpOnly; o kit ignora um que venha no corpo |
| `CENTRAL_SESSION_COOKIE` (`APP_CENTRAL_SESSION_COOKIE=1`) | a sessão central sobrevive a um recarregamento; sem ele o kit a guarda em memória e recarregar recomeça |
| `SPA_INDEX`, modo caminho | página e API na mesma origem: sem CORS, os cookies chegam à API |

`GET /api/auth/config/` diz ao front end o que está ligado
(`central_session_cookie`, `refresh_cookie`).

### O modelo de segurança

- O access token de um workspace fica só em memória: nunca em
  `localStorage`/`sessionStorage`, nunca numa URL, nunca em log.
- Um workspace por vez tem token: quando outro entra, o anterior sai (o
  refresh token dele é revogado) e é esquecido.
- Um 401 dispara um único refresh para todas as requisições que falharam
  juntas; se o refresh for recusado, a sessão sai.
- O token só vai para o endereço do próprio workspace; o passe de entrada só
  vai para o `enter_url` daquele workspace.
- Sair faz o logout de todo workspace para o qual o navegador pode ter um
  cookie de refresh (o ativo e os destravados na sessão central, mesmo depois
  de recarregar a página) e então encerra a sessão central (`forget`).
- Uma sessão que saiu (ou foi descartada) nunca mais faz refresh sozinha: um
  401 atrasado de uma requisição enviada antes não a traz de volta.
- No modo cookie o token de navegador confiável fica no próprio cookie
  HttpOnly, então nenhum token pode ser lido pela página.
- No modo cookie o passe de entrada fica preso ao navegador que o pediu (um
  cookie HttpOnly com um nonce, veja
  [central](central.md#o-passe-fica-preso-ao-navegador)): um script que pegue
  um passe não consegue resgatá-lo em outro lugar. O kit não precisa de nada
  para isso.
- O kit web é para navegadores. Os apps nativos iOS/Android usam rotas
  próprias (`/api/native/v1/`), sem cookies: veja [mobile](mobile.md). Apps
  híbridos (WebViews, Capacitor) são navegadores e usam o kit web.
- Quando a sessão do workspace aberto termina (refresh recusado, logout), o
  login central sai de `done` e volta para `workspaces`.

### Erros

O kit lança `TripaulxApiError {status, code, detail, retryAfter, fields}`. As
telas decidem pelo `code` (veja [central](central.md#erros) e
[contas](accounts.md#erros)) e mostram o `detail`, já traduzido pelo
servidor. Bloqueios (`429`/`423`) trazem `retryAfter`; o estado do login o
transforma em `lockedUntil`. `fields` lê o mapa `fields` do servidor, então um
campo de formulário chamado `code` não perde as mensagens.
