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
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.urls import get_script_prefix
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ..conf import app_settings

REFRESH = "refresh"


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


def read_refresh(request: HttpRequest) -> str:
    """Return the refresh token of the cookie, or ``""``."""
    if not enabled() or not origin_trusted(request):
        return ""
    return str(request.COOKIES.get(app_settings.REFRESH_COOKIE_NAME, ""))


def set_refresh(request: HttpRequest, response: HttpResponse, token: str) -> None:
    """Store ``token`` in the cookie of this workspace."""
    response.set_cookie(
        app_settings.REFRESH_COOKIE_NAME,
        token,
        max_age=int(jwt_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
        httponly=True,
        secure=request.is_secure() or not settings.DEBUG,
        **_options(request),
    )


def clear_refresh(request: HttpRequest, response: HttpResponse) -> None:
    """Remove the cookie of this workspace."""
    if enabled():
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
