"""301 from the English paths agents try when they check who runs a site.

Agents and "AI-ready site" audits request ``/about``, ``/contact``,
``/privacy`` and ``/terms``. A site in another language has those pages under
other names; ``AGENT_TRUST_ALIASES`` maps them, per schema (``"*"`` for all)::

    "AGENT_TRUST_ALIASES": {"*": {"about": "/sobre/", "privacy": "/privacidade/"}}

GET and HEAD only, with or without the trailing slash. An HTMX fragment
request passes through. Point an alias only at a page that delivers what the
English path promises.
"""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse, HttpResponsePermanentRedirect

from ..conf import app_settings
from ..seo.registry import DEFAULT, current_schema


def target(path: str, schema: str | None = None) -> str | None:
    """Return the real page of an English trust path, or ``None``."""
    aliases = app_settings.AGENT_TRUST_ALIASES or {}
    key = path.strip("/")
    for name in (schema or current_schema(), DEFAULT):
        found = (aliases.get(name) or {}).get(key)
        if found:
            return str(found)
    return None


class AgentTrustRedirectMiddleware:
    """``/about``, ``/contact``, ``/privacy`` and ``/terms`` -> the real page."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Keep the next handler."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Redirect a known English trust path; pass anything else on."""
        fragment = request.headers.get("HX-Request") and not request.headers.get(
            "HX-Boosted"
        )
        if request.method in ("GET", "HEAD") and not fragment:
            destination = target(request.path_info)
            if destination is not None and destination != request.path_info:
                query = request.META.get("QUERY_STRING", "")
                return HttpResponsePermanentRedirect(
                    f"{destination}?{query}" if query else destination
                )
        return self.get_response(request)
