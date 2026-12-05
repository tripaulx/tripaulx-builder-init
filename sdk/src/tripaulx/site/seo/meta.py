"""The ``<head>`` tags of a page: title, description, canonical, Open Graph.

One :class:`SeoMeta` per page, built by the view or the template, renders the
whole set (``{% seo_head meta %}``), so no page hand-rolls them and none forgets
the canonical or the image that link previews use.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from django.http import HttpRequest
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString
from django.utils.translation import get_language, to_locale

from ..conf import site_name


@dataclass(frozen=True)
class SeoMeta:
    """What search engines and link previews read from a page."""

    title: str
    description: str = ""
    canonical: str = ""  # path or URL; empty: the request path
    image: str = ""  # URL, absolute path, or a static path such as "img/og.jpg"
    image_alt: str = ""
    type: str = "website"
    robots: str = "index, follow"
    alternates: Mapping[str, str] = field(default_factory=dict)  # hreflang -> path
    site_name: str = ""


def absolute(request: HttpRequest, value: str) -> str:
    """Return ``value`` as an absolute URL (static paths resolved)."""
    if not value or value.startswith(("http://", "https://")):
        return value
    path = value if value.startswith("/") else static(value)
    return request.build_absolute_uri(path)


def og_locale(language: str | None = None) -> str:
    """Return the Open Graph locale of a language code (``pt-br`` -> ``pt_BR``)."""
    return to_locale(language or get_language() or "en")


def render(request: HttpRequest, meta: SeoMeta) -> SafeString:
    """Return the tags of ``meta`` for ``request``."""
    canonical = absolute(request, meta.canonical or request.path)
    image = absolute(request, meta.image)
    properties = [
        ("og:type", meta.type),
        ("og:site_name", meta.site_name or site_name()),
        ("og:title", meta.title),
        ("og:description", meta.description),
        ("og:url", canonical),
        ("og:locale", og_locale()),
        ("og:image", image),
        ("og:image:alt", meta.image_alt),
    ]
    names = [
        ("description", meta.description),
        ("robots", meta.robots),
        ("twitter:card", "summary_large_image" if image else "summary"),
        ("twitter:title", meta.title),
        ("twitter:description", meta.description),
        ("twitter:image", image),
    ]
    head = format_html(
        '<title>{}</title><link rel="canonical" href="{}">', meta.title, canonical
    )
    alternates = format_html_join(
        "",
        '<link rel="alternate" hreflang="{}" href="{}">',
        ((lang, absolute(request, path)) for lang, path in meta.alternates.items()),
    )
    named = format_html_join(
        "", '<meta name="{}" content="{}">', ((k, v) for k, v in names if v)
    )
    props = format_html_join(
        "", '<meta property="{}" content="{}">', ((k, v) for k, v in properties if v)
    )
    return format_html("{}{}{}{}", head, alternates, named, props)
