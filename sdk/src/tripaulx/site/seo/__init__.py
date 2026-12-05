"""SEO of the site: registry, robots.txt, sitemaps, meta tags and JSON-LD."""

from .facts import OpeningHours, Phone, PostalAddress, PublicFacts
from .meta import SeoMeta
from .registry import SeoRegistry, register, register_global, registry
from .robots import Robots
from .sitemaps import Sitemap, SitemapUrl, pages_sitemap

__all__ = [
    "OpeningHours",
    "Phone",
    "PostalAddress",
    "PublicFacts",
    "Robots",
    "SeoMeta",
    "SeoRegistry",
    "Sitemap",
    "SitemapUrl",
    "pages_sitemap",
    "register",
    "register_global",
    "registry",
]
