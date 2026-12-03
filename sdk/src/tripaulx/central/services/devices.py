"""Trusted browsers of the central login.

"Trust this browser" hands the client a token that, for thirty days, stands in
for the e-mail code of ONE address. It never stands in for a password: every
central session starts with all workspaces locked.

With ``CENTRAL_SESSION_COOKIE`` on (browser front ends), the token never
travels in a body: it goes in its own ``HttpOnly``, ``SameSite=Strict``
cookie limited to the central endpoints, so a script in the page cannot copy
it out. ``start/`` and ``devices/forget/`` read it from there. A native app
keeps the token itself (body only), and a token only counts for the client
it was issued to (see :mod:`.installations`).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

from tripaulx.accounts.services import cookies
from tripaulx.accounts.services.sessions import is_native
from tripaulx.vault.pii.network import client_ip

from ..conf import app_settings
from ..models import CentralDevice, hash_token
from . import installations
from .emails import email_candidates
from .sessions import cookie_path


def enabled() -> bool:
    """Whether browsers may be trusted at all."""
    return bool(app_settings.CENTRAL_TRUSTED_DEVICES)


def max_age() -> int:
    """Return the lifetime of a trusted browser, in seconds."""
    return int(app_settings.CENTRAL_DEVICE_MAX_AGE)


def trust(request: HttpRequest, index: str) -> str | None:
    """Trust this browser for the e-mail of ``index``; return the raw token.

    ``index`` is the global blind index the central session holds. ``None``
    when trusted browsers are off.
    """
    if not enabled():
        return None
    retention = timedelta(days=app_settings.CENTRAL_RETENTION_DAYS)
    CentralDevice.objects.filter(expires_at__lt=timezone.now() - retention).delete()
    return CentralDevice.trust(
        ttl=max_age(),
        email_index=index,
        issued_ip=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
        **installations.fields(request),
    )


def recognize(email: str, raw: str, request: HttpRequest | None = None) -> bool:
    """Whether ``raw`` is a trusted device of ``email`` here; mark it as used."""
    if not enabled():
        return False
    device = CentralDevice.find(raw, email_candidates(email))
    if device is None or not installations.matches(request, device):
        return False
    CentralDevice.objects.filter(pk=device.pk).update(last_used_at=timezone.now())
    return True


def forget(raw: str) -> None:
    """Stop trusting the browser that holds ``raw`` (silent when unknown)."""
    if raw:
        CentralDevice.objects.filter(token_hash=hash_token(raw)).delete()


def in_cookie(request: HttpRequest | None = None) -> bool:
    """Whether the token goes in a cookie instead of the body (never native)."""
    return bool(app_settings.CENTRAL_SESSION_COOKIE) and not is_native(request)


def from_request(request: HttpRequest, given: str = "") -> str:
    """Return the token of the body, or of the cookie when that is on."""
    if given or not in_cookie(request):
        return given
    if not cookies.origin_trusted(request):
        return ""
    return str(request.COOKIES.get(app_settings.CENTRAL_DEVICE_COOKIE_NAME, ""))


def attach(request: HttpRequest, response: HttpResponse, body: dict[str, Any]) -> None:
    """Move the ``device_token`` of ``body`` into the cookie when that is on."""
    if not in_cookie(request) or "device_token" not in body:
        return
    response.set_cookie(
        app_settings.CENTRAL_DEVICE_COOKIE_NAME,
        str(body.pop("device_token")),
        max_age=max_age(),
        httponly=True,
        secure=request.is_secure() or not settings.DEBUG,
        samesite="Strict",
        path=cookie_path(),
    )


def detach(response: HttpResponse, request: HttpRequest | None = None) -> None:
    """Remove the device cookie (the browser is no longer trusted)."""
    if in_cookie(request):
        response.delete_cookie(
            app_settings.CENTRAL_DEVICE_COOKIE_NAME,
            path=cookie_path(),
            samesite="Strict",
        )
