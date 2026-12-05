"""When a request asks for the Markdown of a page.

Three ways, all for the same HTML page:

- ``Accept: text/markdown`` preferred over ``text/html`` (agents that negotiate;
  browsers never ask for it);
- ``?mode=agent``, for agents that cannot set headers;
- the page URL plus ``.md`` (``/about.md``, ``/index.md`` for the home page),
  the llms.txt convention.
"""

from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest
from django.urls import Resolver404, resolve

from ..conf import app_settings

MARKDOWN = "text/markdown"


def excluded_prefixes() -> tuple[str, ...]:
    """Return the path prefixes never converted (the admin prefix included)."""
    admin = "/" + str(getattr(settings, "ADMIN_URL_PREFIX", "admin")).strip("/") + "/"
    return (*tuple(app_settings.AGENT_MARKDOWN_EXCLUDE), admin)


def applies(request: HttpRequest) -> bool:
    """Return whether the request is for a public page that may be converted."""
    if not app_settings.AGENT_MARKDOWN or request.method not in ("GET", "HEAD"):
        return False
    if request.headers.get("HX-Request"):
        return False
    return not request.path_info.startswith(excluded_prefixes())


def wants_markdown(request: HttpRequest) -> bool:
    """Return whether ``Accept`` prefers ``text/markdown`` to ``text/html``."""
    if MARKDOWN not in request.headers.get("Accept", ""):
        return False
    return request.get_preferred_type(["text/html", MARKDOWN]) == MARKDOWN


def agent_mode(request: HttpRequest) -> bool:
    """Return whether the query asks for the agent variant (``?mode=agent``)."""
    return request.GET.get("mode") == "agent"


def markdown_suffix_target(request: HttpRequest) -> str | None:
    """Return the page path behind a ``.md`` URL, or ``None``.

    ``/about.md`` maps to ``/about`` or ``/about/`` (whichever resolves) and
    ``/index.md`` or ``/blog/index.md`` to ``/`` or ``/blog/``.
    """
    path = request.path_info
    if not path.endswith(".md"):
        return None
    urlconf = getattr(request, "urlconf", None)
    if _resolves_to_a_view(path, urlconf):
        return None  # a real route ending in .md keeps its own response
    base = path[: -len(".md")]
    if base.endswith("/index"):
        base = base[: -len("index")]
    candidates = (base,) if base.endswith("/") else (base, f"{base}/")
    # A page with its own view wins over the SPA catch-all, which takes any path.
    for candidate in candidates:
        if _resolves_to_a_view(candidate, urlconf):
            return candidate
    for candidate in candidates:
        try:
            resolve(candidate, urlconf=urlconf)
        except Resolver404:
            continue
        return candidate
    return None


def _resolves_to_a_view(path: str, urlconf: str | None) -> bool:
    """Return whether ``path`` has a route of its own (not the SPA catch-all)."""
    try:
        match = resolve(path, urlconf=urlconf)
    except Resolver404:
        return False
    return match.url_name != "spa"
