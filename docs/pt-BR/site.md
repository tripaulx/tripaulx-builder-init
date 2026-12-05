# O site público: SEO, agentes de IA, lançamento e URLs antigas

O `tripaulx.site` dá às páginas públicas de um projeto o que buscadores,
prévias de link e agentes de IA precisam, e as ferramentas para lançar um site
e aposentar o antigo. Num projeto gerado, cada peça vem ligada e fica inerte
até ser configurada.

Versão em inglês: [../site.md](../site.md). As páginas em si (templates Django
com ilhas React compiladas pelo Vite) estão em [front end](frontend.md).

## O que um site responde

| Caminho | O quê |
|---|---|
| `/robots.txt` | buscadores e busca por IA liberados, robôs de treino bloqueados, `Content-Signal`, o sitemap |
| `/sitemap.xml`, `/sitemaps/<nome>.xml` | índice com o `lastmod` real mais novo de cada sitemap; hreflang e imagens |
| `/llms.txt`, `/<seção>/llms.txt` | o guia do site para modelos de linguagem ([llmstxt.org](https://llmstxt.org)) |
| `/llms-full.txt` | o texto completo das páginas principais, renderizado por dentro e em cache |
| qualquer página pública | o HTML, ou o Markdown dela para agentes (abaixo) |

Monte as rotas primeiro nos dois URLconfs (o projeto gerado já faz):
`urlpatterns = [*site_urlpatterns(), ...]`, de `tripaulx.site.urls`.

## O registro

O projeto diz, normalmente num `AppConfig.ready()`, o que cada workspace serve.
`"*"` é o padrão de todo schema sem entrada própria:

```python
from tripaulx.site.agents import Link, LlmsFull, LlmsIndex
from tripaulx.site.seo import PublicFacts, Robots, pages_sitemap, register

register(
    "*",
    robots=Robots(extra_disallow=("/checkout/",)),
    sitemaps={
        "pages": pages_sitemap((("/", "weekly", 1.0), ("/sobre/", "monthly", 0.6)))
    },
    llms=LlmsIndex(
        summary="Imóveis à beira-mar.",
        sections=[("Páginas", [Link("Sobre", "/sobre/")])],
    ),
    llms_full=LlmsFull(("/", "/sobre/")),
    agent_note=lambda: "Os preços mudam todo dia: leia em cada página.",
    facts=PublicFacts(name="Acme Imóveis", url="https://example.com/"),
)
```

- **robots**: sem handler, todo schema recebe `Robots()`; a política fica em
  `ROBOTS_DISALLOW`, `ROBOTS_AI_ALLOW`, `ROBOTS_AI_DENY` e
  `ROBOTS_CONTENT_SIGNAL`.
- **sitemaps**: uma classe construída com o request, com `get_xml()` e,
  opcionalmente, `lastmod()`. Herde de `Sitemap` e devolva `SitemapUrl(path,
  lastmod, changefreq, priority, alternates, images)` em `items()`.
  `register_global(...)` acrescenta sitemaps a todo schema (as páginas de um app).
- **llms**, **llms_sections**, **llms_full**: qualquer objeto com
  `get_llms_content(request)`, ou uma função. Monte o conteúdo com os mesmos
  serviços que as páginas usam, para preços e unidades nunca divergirem.
- **agent_note**: texto que abre toda página em Markdown.
- **facts**: os fatos públicos do negócio (abaixo), ou uma função que os devolve.

## Metatags e dados estruturados

```django
{% load tripaulx_seo %}
{% seo_head meta %}                         {# um SeoMeta montado pela view #}
{% organization_jsonld kind="RealEstateAgent" %}
{% jsonld breadcrumbs %}                    {# qualquer dict #}
{% public_facts as facts %}{{ facts.phone.display }}
```

- `SeoMeta(title, description, canonical, image, image_alt, type, robots,
  alternates)` renderiza o título, o canônico, a descrição, o Open Graph (a
  imagem que as prévias de link mostram) e os cards do Twitter. Caminhos e
  caminhos de estáticos viram URLs absolutas.
- O JSON-LD escreve `<`, `>` e `&` como escapes, então um valor nunca fecha o
  `<script>`; a tag leva o nonce da CSP.
- `PublicFacts` (nome, endereço, telefone, e-mail, horários, perfis) é a fonte
  única de rodapé, página de contato, JSON-LD e llms.txt. `Phone` dá as formas
  `tel:`, de exibição, do schema.org e do WhatsApp de um mesmo número.

## Páginas para agentes de IA (GEO / LLMO)

O `AgentMarkdownMiddleware` serve qualquer página HTML pública em Markdown, a
pedido:

- `Accept: text/markdown` preferido a `text/html` (mesma URL; a página continua
  indexável);
- `?mode=agent` e a URL da página com `.md` (`/sobre.md`, `/index.md`): essas
  variantes são `noindex` e mandam a página HTML como `rel="canonical"`.

O Markdown guarda o conteúdo de leitura: o `<main>` da página sem scripts,
navegação, formulários, diálogos, o aviso de cookies, elementos ocultos e o
cabeçalho e o rodapé do site. Marque qualquer outra moldura com
`data-agent-skip`. Ele abre com um front matter (título, URL canônica, idioma)
e a `agent_note`, e um 404 mantém o status e aponta para `/llms.txt` e
`/sitemap.xml`. Toda página HTML pública também recebe `Vary: Accept` e um
header `Link` para os dois índices.

Renderize o conteúdo no servidor: antes da view, `request.agent_markdown` é
marcado, e o context processor `site` expõe `site.agent`, `site.crawler` e
`site.lazy_load`, para o template renderizar inline as seções preguiçosas para
agentes e robôs. `AGENT_MARKDOWN_EXCLUDE` lista os prefixos nunca convertidos (a
API e o admin sempre são); `AGENT_MARKDOWN: False` desliga.

**Caminhos de confiança.** Agentes conferem `/about`, `/contact`, `/privacy` e
`/terms`. `AGENT_TRUST_ALIASES = {"*": {"about": "/sobre/", "privacy":
"/privacidade/"}}` responde com 301 para as páginas reais.

## Antes do lançamento: a porta

Com `PREVIEW_MODE` ligado (`APP_PREVIEW_MODE=1`, `APP_PREVIEW_CODE=<6+
caracteres>`), as páginas públicas respondem "em breve" e toda resposta é
`noindex`. `?preview` em qualquer URL pede o código; o código certo grava um
cookie por 30 dias. Trocar o código revoga todos os acessos.
`PREVIEW_INDEXABLE_PATHS` lista caminhos exatos que entram no ar antes (uma
landing page). A API, o admin, os estáticos e as sondas ficam fora. Sobrescreva
`tripaulx/site/coming_soon.html` e `tripaulx/site/preview_unlock.html` com a
marca.

## Depois do lançamento: as URLs do site antigo

Cada workspace tem uma tabela de redirects (admin: *Site > Redirecionamentos*).
Só um GET que o site novo responde com 404 é consultado, então páginas que
existem nunca pagam por isso; as respostas ficam em cache
(`REDIRECTS_CACHE_SECONDS`). Uma entrada exata `caminho?query` ganha; senão o
caminho casa e a query do request (tags de campanha) é levada adiante. O
contador de acessos mostra o que ainda é usado.

Carregue o mapa de um CSV com as colunas `from,to`:

```bash
uv run python manage.py import_redirects site-antigo.csv --schema acme --dry-run
uv run python manage.py import_redirects site-antigo.csv --schema acme
```

Cada linha é conferida antes: valor vazio, linha que aponta para si mesma ou
cadeia (um endereço novo que também é antigo) é informado e nada é salvo.

## Consentimento e analytics

Inclua `tripaulx/site/consent_mode.html` no `<head>` antes de qualquer tag
manager: Google Consent Mode v2 com analytics e anúncios negados até o visitante
aceitar (o banner grava `cookies_accepted` e chama `gtag("consent", "update",
...)`). Acrescente as origens do tag manager ao `SECURE_CSP`.

## Configurações (`TRIPAULX`)

| Chave | Padrão | |
|---|---|---|
| `SITE_NAME` | `APP_NAME` | nome no robots.txt e no llms.txt |
| `ROBOTS_DISALLOW`, `ROBOTS_AI_ALLOW`, `ROBOTS_AI_DENY`, `ROBOTS_CONTENT_SIGNAL` | ver `conf.py` | a política de robôs |
| `AGENT_MARKDOWN`, `AGENT_MARKDOWN_EXCLUDE` | ligado, prefixos técnicos | Markdown para agentes |
| `AGENT_TRUST_ALIASES` | `{}` | caminhos de confiança em inglês por schema |
| `LLMS_FULL_CACHE_SECONDS` | `3600` | cache do llms-full.txt |
| `PREVIEW_MODE`, `PREVIEW_CODE`, `PREVIEW_SCHEMAS`, `PREVIEW_INDEXABLE_PATHS`, `PREVIEW_EXEMPT_PREFIXES` | desligado | a porta |
| `REDIRECTS_CACHE_SECONDS` | `300` | cache das consultas de redirect |

A ordem dos middlewares (`tripaulx.settings.middleware`): a porta, os redirects
de confiança, os redirects do site antigo e o Markdown, depois do
`LocaleMiddleware` e antes do `CommonMiddleware`. System checks:
`tripaulx.E008` quando a porta está ligada sem código.
