"""Pre-launch gate: the site stays hidden until the launch.

While ``PREVIEW_MODE`` is on (in the schemas of ``PREVIEW_SCHEMAS``):

- a visitor without access sees "coming soon" (200, ``no-store``);
- ``?preview`` on any URL asks for ``PREVIEW_CODE``; the right code sets an
  access cookie (30 days) and returns to the URL without the parameter. The
  cookie is an HMAC of the code with ``SECRET_KEY``: changing the code revokes
  every access given. Wrong codes are limited per address;
- every response is ``noindex, nofollow`` and robots.txt is ``Disallow: /``,
  except the exact paths of ``PREVIEW_INDEXABLE_PATHS`` (a landing page that
  goes live before the site does).

The API, the admin, static files, probes and ``.well-known`` stay outside.
Override ``tripaulx/site/coming_soon.html`` and ``preview_unlock.html``.
"""

from __future__ import annotations

from collections.abc import Callable
import hashlib
import hmac
from urllib.parse import urlencode

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.utils.crypto import constant_time_compare

from tripaulx.vault.pii.network import client_ip, ip_key

from .conf import app_settings
from .seo.registry import current_schema

PARAM = "preview"
COOKIE = "tpsdk_preview"
_FIELD = "code"
_MAX_AGE = 30 * 24 * 60 * 60
_ATTEMPTS = 10  # wrong codes per address every 15 minutes
_EXEMPT = ("/api/", "/static/", "/media/", "/healthz", "/readyz", "/i18n/")
_EXEMPT += ("/.well-known/", "/favicon")


def active() -> bool:
    """Return whether the gate applies to the current schema."""
    schemas = tuple(app_settings.PREVIEW_SCHEMAS)
    return bool(app_settings.PREVIEW_MODE) and (
        "*" in schemas or current_schema() in schemas
    )


def _token() -> str:
    """Return the expected cookie value (it never reveals the code)."""
    message = f"{current_schema()}:preview:{app_settings.PREVIEW_CODE}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def _exempt(path: str) -> bool:
    """Return whether ``path`` stays outside the gate."""
    if path in tuple(app_settings.PREVIEW_INDEXABLE_PATHS):
        return True  # exact match: "/" as a prefix would open the whole site
    admin = "/" + str(getattr(settings, "ADMIN_URL_PREFIX", "admin")).strip("/") + "/"
    prefixes = (*_EXEMPT, admin, *tuple(app_settings.PREVIEW_EXEMPT_PREFIXES))
    return path.startswith(prefixes)


def _no_store(response: HttpResponse) -> HttpResponse:
    """Keep gate pages out of every cache and every index."""
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


def _too_many(request: HttpRequest) -> bool:
    """Count a wrong code; return whether the address hit the limit."""
    key = f"tpsdk-site:preview:{ip_key(client_ip(request))}"
    attempts = cache.get(key, 0) + 1
    cache.set(key, attempts, 15 * 60)
    return attempts > _ATTEMPTS


def _unlock(request: HttpRequest) -> HttpResponse:
    """Show the code form; on the right code, set the cookie and go back."""
    error = False
    if request.method == "POST":
        code = (request.POST.get(_FIELD) or "").strip()
        if not _too_many(request) and constant_time_compare(
            code, str(app_settings.PREVIEW_CODE)
        ):
            query = request.GET.copy()
            query.pop(PARAM, None)
            target = (
                f"{request.path}?{urlencode(query, doseq=True)}"
                if query
                else request.path
            )
            response = HttpResponseRedirect(target)
            response.set_cookie(
                COOKIE, _token(), max_age=_MAX_AGE, httponly=True,
                samesite="Lax", secure=request.is_secure(),
            )  # fmt: skip
            return response
        error = True
    page = render(request, "tripaulx/site/preview_unlock.html", {"error": error})
    return _no_store(page)


class PreviewGateMiddleware:
    """Hide the site behind a code until the launch."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        """Keep the next handler."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Answer the gate, or the page with ``noindex`` while it is on."""
        if not active():
            return self.get_response(request)
        path = request.path_info
        if path == "/robots.txt":
            allows = "".join(
                f"Allow: {p}$\n" for p in app_settings.PREVIEW_INDEXABLE_PATHS
            )
            return HttpResponse(f"User-agent: *\n{allows}Disallow: /\n", "text/plain")
        if not _exempt(path):
            unlocked = constant_time_compare(request.COOKIES.get(COOKIE, ""), _token())
            if not unlocked and PARAM in request.GET:
                return _unlock(request)
            if not unlocked:
                return _no_store(render(request, "tripaulx/site/coming_soon.html"))
        response = self.get_response(request)
        if path not in tuple(app_settings.PREVIEW_INDEXABLE_PATHS):
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response
