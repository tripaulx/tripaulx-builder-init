"""robots.txt, sitemaps and llms.txt of the current site, from the registry."""

from __future__ import annotations

from typing import Any

from django.http import Http404, HttpRequest, HttpResponse
from django.views.decorators.http import require_safe

from .seo.registry import registry
from .seo.robots import Robots, base_url
from .seo.sitemaps import sitemap_index

_TEXT = "text/plain; charset=utf-8"
_XML = "application/xml; charset=utf-8"


def _text(handler: Any, method: str, request: HttpRequest) -> str:
    """Call a handler's ``method``, or the handler itself when it is callable."""
    function = getattr(handler, method, None) or handler
    return str(function(request))


@require_safe
def robots_txt(request: HttpRequest) -> HttpResponse:
    """Return robots.txt (the default policy without a registered handler)."""
    handler = registry.get("robots") or Robots()
    return HttpResponse(_text(handler, "get_robots_content", request), _TEXT)


@require_safe
def llms_txt(request: HttpRequest, prefix: str = "") -> HttpResponse:
    """Return the site's llms.txt, or the one of a section (``/blog/llms.txt``)."""
    handler = registry.section(f"/{prefix}") if prefix else registry.get("llms")
    if handler is None:
        raise Http404("llms.txt is not configured")
    return HttpResponse(_text(handler, "get_llms_content", request), _TEXT)


@require_safe
def llms_full_txt(request: HttpRequest) -> HttpResponse:
    """Return llms-full.txt, the full text of the main pages."""
    handler = registry.get("llms_full")
    if handler is None:
        raise Http404("llms-full.txt is not configured")
    return HttpResponse(_text(handler, "get_llms_content", request), _TEXT)


def _lastmod(sitemap: Any) -> str:
    """Return a sitemap's newest date for the index (``""`` if unknown)."""
    function = getattr(sitemap, "lastmod", None)
    try:
        return str(function() or "") if callable(function) else ""
    except Exception:  # noqa: BLE001 - a date never breaks the index
        return ""


@require_safe
def sitemap_xml(request: HttpRequest) -> HttpResponse:
    """Return the sitemap index of the registered sitemaps."""
    entries = [
        (name, _lastmod(factory(request)))
        for name, factory in sorted(registry.sitemaps().items())
    ]
    return HttpResponse(sitemap_index(base_url(request), entries), _XML)


@require_safe
def sitemap_section(request: HttpRequest, name: str) -> HttpResponse:
    """Return one sitemap of the index."""
    factory = registry.sitemaps().get(name)
    if factory is None:
        raise Http404("Unknown sitemap")
    sitemap = factory(request)
    xml = sitemap.get_xml() if hasattr(sitemap, "get_xml") else str(sitemap)
    return HttpResponse(xml, _XML)
