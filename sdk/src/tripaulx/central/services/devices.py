"""Trusted browsers of the central login.

"Trust this browser" hands the client a token that, for thirty days, stands in
for the e-mail code of ONE address. It never stands in for a password: every
central session starts with all workspaces locked.
"""

from __future__ import annotations

from django.http import HttpRequest
from django.utils import timezone

from tripaulx.accounts.services.trusted_devices import client_ip

from ..conf import app_settings
from ..models import CentralDevice, hash_token


def enabled() -> bool:
    """Whether browsers may be trusted at all."""
    return bool(app_settings.CENTRAL_TRUSTED_DEVICES)


def max_age() -> int:
    """Return the lifetime of a trusted browser, in seconds."""
    return int(app_settings.CENTRAL_DEVICE_MAX_AGE)


def trust(request: HttpRequest, email: str) -> str | None:
    """Trust this browser for ``email``; return the raw token (``None`` if off)."""
    if not enabled():
        return None
    CentralDevice.objects.filter(expires_at__lt=timezone.now()).delete()
    return CentralDevice.trust(
        ttl=max_age(),
        email=email,
        issued_ip=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
    )


def recognize(email: str, raw: str) -> bool:
    """Whether ``raw`` is a trusted browser of ``email``; mark it as used."""
    if not enabled():
        return False
    device = CentralDevice.find(raw, email)
    if device is None:
        return False
    CentralDevice.objects.filter(pk=device.pk).update(last_used_at=timezone.now())
    return True


def forget(raw: str) -> None:
    """Stop trusting the browser that holds ``raw`` (silent when unknown)."""
    if raw:
        CentralDevice.objects.filter(token_hash=hash_token(raw)).delete()
