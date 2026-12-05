"""Sitemaps: URLs with real ``lastmod``, hreflang alternates and images.

A sitemap is a class built with the request; subclass :class:`Sitemap` and
yield :class:`SitemapUrl` from ``items()``, or use :func:`pages_sitemap` for a
fixed list of pages.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from xml.sax.saxutils import escape, quoteattr

from django.http import HttpRequest

from .robots import base_url

_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_XHTML = 'xmlns:xhtml="http://www.w3.org/1999/xhtml"'
_IMAGE = 'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"'
#: ``(path, changefreq, priority)`` of :func:`pages_sitemap`.
PageRecord = tuple[str, str, float]


def iso(value: date | datetime | str | None) -> str:
    """Return a W3C date (``YYYY-MM-DD``) or ``""``."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value or "")


@dataclass(frozen=True)
class SitemapUrl:
    """One ``<url>``; paths are joined to the site's origin."""

    path: str
    lastmod: date | datetime | str | None = None
    changefreq: str = ""
    priority: float | None = None
    alternates: Mapping[str, str] = field(default_factory=dict)  # hreflang -> path
    images: tuple[str, ...] = ()


def _absolute(origin: str, path: str) -> str:
    """Join a path to the origin, leaving absolute URLs alone."""
    return path if path.startswith(("http://", "https://")) else f"{origin}{path}"


def _url_xml(origin: str, url: SitemapUrl) -> str:
    """Return the ``<url>`` element of one entry."""
    parts = [f"<loc>{escape(_absolute(origin, url.path))}</loc>"]
    if modified := iso(url.lastmod):
        parts.append(f"<lastmod>{modified}</lastmod>")
    if url.changefreq:
        parts.append(f"<changefreq>{url.changefreq}</changefreq>")
    if url.priority is not None:
        parts.append(f"<priority>{url.priority:.1f}</priority>")
    for lang, path in url.alternates.items():
        href = quoteattr(_absolute(origin, path))
        parts.append(f'<xhtml:link rel="alternate" hreflang="{lang}" href={href}/>')
    for image in url.images:
        loc = escape(_absolute(origin, image))
        parts.append(f"<image:image><image:loc>{loc}</image:loc></image:image>")
    return "<url>" + "".join(parts) + "</url>"


def urlset(origin: str, urls: Iterable[SitemapUrl]) -> str:
    """Return a ``<urlset>`` document."""
    entries = list(urls)
    namespaces = [_NS]
    if any(url.alternates for url in entries):
        namespaces.append(_XHTML)
    if any(url.images for url in entries):
        namespaces.append(_IMAGE)
    body = "\n".join(_url_xml(origin, url) for url in entries)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<urlset {' '.join(namespaces)}>\n{body}\n</urlset>\n"
    )


def sitemap_index(origin: str, entries: Iterable[tuple[str, str]]) -> str:
    """Return a ``<sitemapindex>`` of ``(name, lastmod)`` pairs."""
    items = []
    for name, modified in entries:
        loc = escape(f"{origin}/sitemaps/{name}.xml")
        stamp = f"<lastmod>{modified}</lastmod>" if modified else ""
        items.append(f"<sitemap><loc>{loc}</loc>{stamp}</sitemap>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<sitemapindex {_NS}>\n" + "\n".join(items) + "\n</sitemapindex>\n"
    )


class Sitemap:
    """Base sitemap: override :meth:`items`."""

    def __init__(self, request: HttpRequest) -> None:
        """Keep the request (its origin builds absolute URLs)."""
        self.request = request

    def items(self) -> Iterable[SitemapUrl]:
        """Return the URLs of this sitemap."""
        return ()

    def get_xml(self) -> str:
        """Return the ``<urlset>`` document."""
        return urlset(base_url(self.request), self.items())

    def lastmod(self) -> str:
        """Return the newest ``lastmod`` of the items, for the index."""
        return max((iso(url.lastmod) for url in self.items()), default="")


def pages_sitemap(
    pages: Iterable[PageRecord] | Callable[[], Iterable[PageRecord]],
    lastmod: date | str | None = None,
) -> type[Sitemap]:
    """Return a sitemap class of fixed pages ``(path, changefreq, priority)``."""

    class PagesSitemap(Sitemap):
        def items(self) -> Iterable[SitemapUrl]:
            records = pages() if callable(pages) else pages
            for path, changefreq, priority in records:
                yield SitemapUrl(path, lastmod, changefreq, priority)

    return PagesSitemap
