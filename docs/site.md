# The public site: SEO, AI agents, launch and old URLs

`tripaulx.site` gives a project's public pages what search engines, link
previews and AI agents need, and the tools to launch a site and retire an old
one. Every piece is on in a generated project and inert until configured.

Portuguese version: [pt-BR/site.md](pt-BR/site.md). The pages themselves
(Django templates with React islands built by Vite) are in
[frontend](frontend.md).

## What a site answers

| Path | What |
|---|---|
| `/robots.txt` | search engines and AI search welcome, training crawlers out, `Content-Signal`, the sitemap |
| `/sitemap.xml`, `/sitemaps/<name>.xml` | index with the newest real `lastmod` of each sitemap; hreflang and images |
| `/llms.txt`, `/<section>/llms.txt` | the site's guide for language models ([llmstxt.org](https://llmstxt.org)) |
| `/llms-full.txt` | the full text of the main pages, rendered from inside and cached |
| any public page | the HTML, or its Markdown for agents (below) |

Mount the routes first in both URLconfs (a generated project does it):
`urlpatterns = [*site_urlpatterns(), ...]` from `tripaulx.site.urls`.

## The registry

A project says, usually in an `AppConfig.ready()`, what each workspace serves.
`"*"` is the default of every schema without its own entry:

```python
from tripaulx.site.agents import Link, LlmsFull, LlmsIndex
from tripaulx.site.seo import PublicFacts, Robots, pages_sitemap, register

register(
    "*",
    robots=Robots(extra_disallow=("/checkout/",)),
    sitemaps={
        "pages": pages_sitemap((("/", "weekly", 1.0), ("/about/", "monthly", 0.6)))
    },
    llms=LlmsIndex(
        summary="Homes by the sea.", sections=[("Pages", [Link("About", "/about/")])]
    ),
    llms_full=LlmsFull(("/", "/about/")),
    agent_note=lambda: "Prices change daily: read them on each page.",
    facts=PublicFacts(name="Acme Homes", url="https://example.com/"),
)
```

- **robots**: without a handler every schema gets `Robots()`; the policy lives
  in `ROBOTS_DISALLOW`, `ROBOTS_AI_ALLOW`, `ROBOTS_AI_DENY` and
  `ROBOTS_CONTENT_SIGNAL`.
- **sitemaps**: a class built with the request, with `get_xml()` and
  optionally `lastmod()`. Subclass `Sitemap` and yield `SitemapUrl(path,
  lastmod, changefreq, priority, alternates, images)` from `items()`.
  `register_global(...)` adds sitemaps to every schema (an app's own pages).
- **llms**, **llms_sections**, **llms_full**: anything with
  `get_llms_content(request)`, or a plain callable. Build their content from the
  same services the pages use, so prices and units never diverge.
- **agent_note**: text that opens every Markdown page.
- **facts**: the business's public facts (below), or a callable returning them.

## Meta tags and structured data

```django
{% load tripaulx_seo %}
{% seo_head meta %}                         {# a SeoMeta built by the view #}
{% organization_jsonld kind="RealEstateAgent" %}
{% jsonld breadcrumbs %}                    {# any dict #}
{% public_facts as facts %}{{ facts.phone.display }}
```

- `SeoMeta(title, description, canonical, image, image_alt, type, robots,
  alternates)` renders the title, the canonical, the description, Open Graph
  (the image link previews show) and Twitter cards. Paths and static paths
  become absolute URLs.
- JSON-LD writes `<`, `>` and `&` as escapes, so a value can never close the
  `<script>`; the tag carries the CSP nonce.
- `PublicFacts` (name, address, phone, e-mail, hours, profiles) is the one
  source of footer, contact page, JSON-LD and llms.txt. `Phone` gives the
  `tel:`, display, schema.org and WhatsApp forms of one number.

## Pages for AI agents (GEO / LLMO)

`AgentMarkdownMiddleware` serves every public HTML page as Markdown on request:

- `Accept: text/markdown` preferred over `text/html` (same URL; the page stays
  indexable);
- `?mode=agent`, and the page URL plus `.md` (`/about.md`, `/index.md`): these
  variants are `noindex` and send the HTML page as `rel="canonical"`.

The Markdown keeps the reading content: the page's `<main>` without scripts,
navigation, forms, dialogs, the cookie notice, hidden elements and the site's
header and footer. Mark any other frame with `data-agent-skip`. It opens with a
front matter (title, canonical URL, language) and the `agent_note`, and a 404
keeps its status and points at `/llms.txt` and `/sitemap.xml`. Every public
HTML page also gets `Vary: Accept` and a `Link` header to both indexes.

Render the content on the server: before the view, `request.agent_markdown` is
set, and the `site` context processor exposes `site.agent`, `site.crawler` and
`site.lazy_load` so a template renders lazy sections inline for agents and
crawlers. `AGENT_MARKDOWN_EXCLUDE` lists the prefixes never converted (the API
and the admin always are); `AGENT_MARKDOWN: False` turns it off.

**Trust paths.** Agents check `/about`, `/contact`, `/privacy` and `/terms`.
`AGENT_TRUST_ALIASES = {"*": {"about": "/sobre/", "privacy": "/privacidade/"}}`
answers them with a 301 to the real pages.

## Before the launch: the gate

With `PREVIEW_MODE` on (`APP_PREVIEW_MODE=1`, `APP_PREVIEW_CODE=<6+ characters>`)
the public pages answer "coming soon" and every response is `noindex`.
`?preview` on any URL asks for the code; the right code sets a cookie for 30
days. Changing the code revokes every access. `PREVIEW_INDEXABLE_PATHS` lists
exact paths that go live early (a landing page). The API, the admin, static
files and probes stay outside. Override `tripaulx/site/coming_soon.html` and
`tripaulx/site/preview_unlock.html` with the brand.

## After the launch: the old site's URLs

Each workspace has a table of redirects (admin: *Website > Redirects*). Only a
GET that the new site answers with 404 is looked up, so existing pages never
pay for it; answers are cached (`REDIRECTS_CACHE_SECONDS`). An exact
`path?query` entry wins; otherwise the path matches and the request's query
(campaign tags) is carried over. The hit counter shows what is still in use.

Load the map from a CSV with the columns `from,to`:

```bash
uv run python manage.py import_redirects old-site.csv --schema acme --dry-run
uv run python manage.py import_redirects old-site.csv --schema acme
```

Every line is checked first: an empty value, a line pointing at itself or a
chain (a new address that is also an old one) is reported and nothing is saved.

## Consent and analytics

Include `tripaulx/site/consent_mode.html` in `<head>` before any tag manager:
Google Consent Mode v2 with analytics and ads denied until the visitor accepts
(the banner stores `cookies_accepted` and calls `gtag("consent", "update", ...)`).
Add the tag manager's origins to `SECURE_CSP`.

## Settings (`TRIPAULX`)

| Key | Default | |
|---|---|---|
| `SITE_NAME` | `APP_NAME` | name in robots.txt and llms.txt |
| `ROBOTS_DISALLOW`, `ROBOTS_AI_ALLOW`, `ROBOTS_AI_DENY`, `ROBOTS_CONTENT_SIGNAL` | see `conf.py` | the robots policy |
| `AGENT_MARKDOWN`, `AGENT_MARKDOWN_EXCLUDE` | on, technical prefixes | Markdown for agents |
| `AGENT_TRUST_ALIASES` | `{}` | English trust paths per schema |
| `LLMS_FULL_CACHE_SECONDS` | `3600` | cache of llms-full.txt |
| `PREVIEW_MODE`, `PREVIEW_CODE`, `PREVIEW_SCHEMAS`, `PREVIEW_INDEXABLE_PATHS`, `PREVIEW_EXEMPT_PREFIXES` | off | the gate |
| `REDIRECTS_CACHE_SECONDS` | `300` | cache of redirect lookups |

The middleware order (`tripaulx.settings.middleware`): the gate, the trust
redirects, the old-site redirects and the Markdown, after `LocaleMiddleware` and
before `CommonMiddleware`. System checks: `tripaulx.E008` when the gate is on
without a code.
