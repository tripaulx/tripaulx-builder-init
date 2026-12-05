"""Defaults of the website app, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

#: Paths no robot should crawl (technical and private areas).
DEFAULT_DISALLOW: tuple[str, ...] = (
    "/admin/",
    "/api/",
    "/healthz",
    "/readyz",
    "/i18n/",
    "/w/",
)

app_settings = AppSettings(
    {
        # --- Vite ----------------------------------------------------------
        # The manifest.json of the Vite build. Keep it OUTSIDE every
        # STATICFILES_DIRS folder (Vite writes it to <outDir>/.vite/), so it is
        # never published. Empty: the tags render nothing.
        "VITE_MANIFEST": "",
        # Static path of the build's ``base`` (``base: "/static/app/"`` in
        # vite.config.ts gives "app/"): manifest files are resolved under it.
        "VITE_STATIC_PREFIX": "app/",
        # Dev server with hot reload (e.g. "http://localhost:5173"). Only read
        # while DEBUG is on; then the tags point at it instead of the manifest.
        "VITE_DEV_SERVER": "",
        # --- SEO -----------------------------------------------------------
        # Name used in robots.txt and llms.txt; empty uses APP_NAME.
        "SITE_NAME": "",
        "ROBOTS_DISALLOW": DEFAULT_DISALLOW,
        # AI search and citation crawlers that may read the site.
        "ROBOTS_AI_ALLOW": (
            "OAI-SearchBot",
            "ChatGPT-User",
            "PerplexityBot",
            "Perplexity-User",
            "ClaudeBot",
            "Claude-User",
            "Google-Extended",
            "Applebot-Extended",
        ),
        # Crawlers that collect training data: Disallow: / for each.
        "ROBOTS_AI_DENY": ("GPTBot", "CCBot", "Bytespider", "meta-externalagent"),
        # Content-Signal line of robots.txt; empty leaves it out.
        "ROBOTS_CONTENT_SIGNAL": "search=yes, ai-input=yes, ai-train=no",
        # --- Agents (GEO / LLMO) -------------------------------------------
        # Pages as Markdown for agents (Accept: text/markdown, ?mode=agent or
        # the page URL plus ".md"), and the Link/Vary headers on HTML pages.
        "AGENT_MARKDOWN": True,
        # Path prefixes never converted (the admin prefix is always added).
        "AGENT_MARKDOWN_EXCLUDE": ("/api/", "/static/", "/media/", "/w/", "/i18n/"),
        # Seconds the llms-full.txt document stays cached.
        "LLMS_FULL_CACHE_SECONDS": 3600,
        # English paths agents try to check a business -> the real page, per
        # schema ("*" for every workspace): {"*": {"about": "/sobre/"}}.
        "AGENT_TRUST_ALIASES": {},
        # --- Pre-launch gate -----------------------------------------------
        # While on, the public pages answer "coming soon" unless the visitor
        # unlocked them with PREVIEW_CODE at ?preview. Schemas: "*" for all.
        "PREVIEW_MODE": False,
        "PREVIEW_CODE": "",
        "PREVIEW_SCHEMAS": ("*",),
        # Exact paths published before the launch (indexable, no gate).
        "PREVIEW_INDEXABLE_PATHS": (),
        # Prefixes outside the gate besides the API, admin, static and probes.
        "PREVIEW_EXEMPT_PREFIXES": (),
        # --- Redirects of the old site -------------------------------------
        # Seconds a looked-up redirect (or its absence) stays cached.
        "REDIRECTS_CACHE_SECONDS": 300,
    }
)


def site_name() -> str:
    """Return SITE_NAME, or APP_NAME when it is empty."""
    from tripaulx.core.conf import app_settings as core_settings

    return str(app_settings.SITE_NAME or core_settings.APP_NAME)
