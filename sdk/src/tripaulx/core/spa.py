"""Serve a built front end (a single-page app) next to the API.

A browser front end built to static files (``index.html`` plus hashed assets)
can be served by the project itself, on one origin with the API. That is what
path-routed workspaces need: the page at ``/w/<id>/...`` and the API at
``/w/<id>/api/...`` share the origin, so the refresh cookie (path
``/w/<id>/``) reaches the API with no CORS at all.

Add the catch-all LAST in both URLconfs::

    from tripaulx.core.spa import spa_urlpatterns

    urlpatterns += spa_urlpatterns()

Every path whose first segment is not in ``SPA_EXCLUDE`` (nor the admin
prefix) answers ``SPA_INDEX`` with a strict Content-Security-Policy and
``Cache-Control: no-cache``, so a new deploy is picked up at once while the
hashed assets stay cacheable. The assets themselves are static files
(WhiteNoise). With ``SPA_INDEX`` empty the catch-all answers 404, exactly like
having no route.
"""

from __future__ import annotations

from pathlib import Path
import re

from django.conf import settings
from django.http import HttpRequest
from django.urls import URLPattern, re_path

from tripaulx.tenants.services import routing
from tripaulx.tenants.services.domains import workspace_origin_template

from .conf import app_settings

#: Default policy: scripts and connections only from this origin, no plugins,
#: no framing, no ``<base>`` hijack. Inline styles stay allowed because many
#: component libraries inject ``<style>`` tags; inline scripts never are.
DEFAULT_CSP: dict[str, tuple[str, ...]] = {
    "default-src": ("'self'",),
    "script-src": ("'self'",),
    "style-src": ("'self'", "'unsafe-inline'"),
    "img-src": ("'self'", "data:", "blob:"),
    "font-src": ("'self'", "data:"),
    "connect-src": ("'self'",),
    "object-src": ("'none'",),
    "base-uri": ("'self'",),
    "form-action": ("'self'",),
    "frame-ancestors": ("'none'",),
}

_cache: dict[str, tuple[float, str]] = {}


def excluded_segments() -> tuple[str, ...]:
    """Return the first path segments the catch-all never answers."""
    admin = str(getattr(settings, "ADMIN_URL_PREFIX", "admin")).strip("/")
    return (*tuple(app_settings.SPA_EXCLUDE), admin)


def content_security_policy(request: HttpRequest) -> str:
    """Return the policy of the page, or ``""`` when it is turned off.

    Outside path mode the API of a workspace lives on its own subdomain, so
    the default ``connect-src`` also allows the workspace origins
    (``https://*.example.com``).
    """
    configured = app_settings.SPA_CSP
    policy = dict(DEFAULT_CSP if configured is None else configured)
    if configured is None and routing.mode() != routing.PATH:
        wildcard = workspace_origin_template(request).replace("{subdomain}", "*")
        policy["connect-src"] = (*policy["connect-src"], wildcard)
    return "; ".join(
        f"{name} {' '.join(sources)}".strip() for name, sources in policy.items()
    )


def read_index() -> str | None:
    """Return the text of ``SPA_INDEX``, re-read only when the file changes."""
    configured = str(app_settings.SPA_INDEX or "")
    if not configured:
        return None
    path = Path(configured)
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    cached = _cache.get(configured)
    if cached is not None and cached[0] == mtime:
        return cached[1]
    text = path.read_text(encoding="utf-8")
    _cache[configured] = (mtime, text)
    return text


def spa_urlpatterns() -> list[URLPattern]:
    """Return the catch-all route; put it after every other route."""
    from .views.spa import spa_index

    names = "|".join(re.escape(segment) for segment in excluded_segments())
    return [re_path(rf"^(?!(?:{names})(?:/|$)).*$", spa_index, name="spa")]
