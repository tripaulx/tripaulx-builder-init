"""Optional cookie that keeps the refresh token away from scripts.

By default the refresh token travels in the JSON body and the client stores
it. With ``REFRESH_COOKIE`` on, every response that would carry a refresh
token puts it in an ``HttpOnly`` cookie instead, and the refresh and logout
endpoints read it from there. A script injected in the page can then use the
session while the page is open, but cannot copy the refresh token out.

The cookie is ``SameSite=Strict`` and scoped to the root of the workspace
(``/`` on its own hostname, ``/w/<id>/`` when routed by path), so the browser
only sends it to that workspace. A request that carries an ``Origin`` must
come from the page's own origin or from an origin the project trusts.

The public schema (platform staff) uses its own name,
``<REFRESH_COOKIE_NAME>_public``. In path mode its cookie (path ``/``) is also
sent to every ``/w/<id>/`` below it, and with the same name the browser would
hand a workspace two cookies; Django keeps one of them, often the wrong one.
A public cookie still under the old name is read once more on the public
schema and replaced by the new one. When a name does appear twice, the first
value counts: browsers list the cookie of the longest (most specific) path
first.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.http.cookie import parse_cookie
from django.urls import get_script_prefix
from django_tenants.utils import get_public_schema_name
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ..conf import app_settings

REFRESH = "refresh"
#: Suffix of the refresh cookie of the public schema.
PUBLIC_SUFFIX = "_public"


def enabled() -> bool:
    """Whether the refresh token goes in a cookie instead of the body."""
    return bool(app_settings.REFRESH_COOKIE)


def origin_trusted(request: HttpRequest) -> bool:
    """Whether a cookie may be used by this request.

    No ``Origin`` (a client that is not a browser) passes: it holds the cookie
    because it was given to it. A browser request must come from the same
    origin or from one listed in ``CORS_ALLOWED_ORIGINS`` or
    ``CSRF_TRUSTED_ORIGINS``.
    """
    origin = request.headers.get("Origin", "").rstrip("/")
    if not origin:
        return True
    own = f"{request.scheme}://{request.get_host()}"
    trusted = (
        *getattr(settings, "CORS_ALLOWED_ORIGINS", ()),
        *getattr(settings, "CSRF_TRUSTED_ORIGINS", ()),
    )
    return origin == own or origin in {str(item).rstrip("/") for item in trusted}


def _options(request: HttpRequest) -> dict[str, Any]:
    """Attributes shared by setting and deleting the cookie."""
    return {"path": get_script_prefix(), "samesite": "Strict"}


def _on_public() -> bool:
    """Whether the current schema is the public one."""
    return bool(connection.schema_name == get_public_schema_name())


def public_name() -> str:
    """Return the name of the refresh cookie of the public schema."""
    return f"{app_settings.REFRESH_COOKIE_NAME}{PUBLIC_SUFFIX}"


def cookie_name() -> str:
    """Return the name of the refresh cookie of the current schema."""
    return public_name() if _on_public() else str(app_settings.REFRESH_COOKIE_NAME)


def _first(request: HttpRequest, name: str) -> str:
    """Return the first value of cookie ``name`` (the most specific path)."""
    for chunk in request.META.get("HTTP_COOKIE", "").split(";"):
        value = parse_cookie(chunk).get(name)
        if value is not None:
            return str(value)
    return ""


def _legacy(request: HttpRequest) -> str:
    """Return a public cookie still under the old name (public schema only)."""
    return _first(request, app_settings.REFRESH_COOKIE_NAME) if _on_public() else ""


def read_refresh(request: HttpRequest) -> str:
    """Return the refresh token of this schema's cookie, or ``""``."""
    if not enabled() or not origin_trusted(request):
        return ""
    return _first(request, cookie_name()) or _legacy(request)


def set_refresh(request: HttpRequest, response: HttpResponse, token: str) -> None:
    """Store ``token`` in the cookie of this schema (and drop an old-name one)."""
    response.set_cookie(
        cookie_name(),
        token,
        max_age=int(jwt_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
        httponly=True,
        secure=request.is_secure() or not settings.DEBUG,
        **_options(request),
    )
    if _legacy(request):
        response.delete_cookie(app_settings.REFRESH_COOKIE_NAME, **_options(request))


def clear_refresh(request: HttpRequest, response: HttpResponse) -> None:
    """Remove the cookie of this schema (and an old-name one on the public)."""
    if not enabled():
        return
    response.delete_cookie(cookie_name(), **_options(request))
    if _legacy(request):
        response.delete_cookie(app_settings.REFRESH_COOKIE_NAME, **_options(request))


def move_refresh(request: HttpRequest, response: HttpResponse) -> None:
    """Take the refresh token out of a response body and put it in the cookie.

    Looks at the body itself and at a nested ``session`` (signup and
    registration answer with one).
    """
    if not enabled():
        return
    data = getattr(response, "data", None)
    for body in (data, data.get("session") if isinstance(data, dict) else None):
        if isinstance(body, dict) and body.get(REFRESH):
            set_refresh(request, response, str(body.pop(REFRESH)))
            return
