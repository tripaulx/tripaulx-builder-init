"""Relying-party identity and challenge storage for WebAuthn.

**The RP ID and origin come from the request**, not from a constant: a
passkey is bound to a domain, and the browser requires the RP ID to be the
page's own domain or a registrable suffix of it. Each workspace has its own
subdomain, so a fixed value would serve one and break the others.
``WEBAUTHN_RP_ID`` still wins when set (to pin a parent domain), and
``WEBAUTHN_ORIGINS`` adds origins to the request's own.

A native route has no page: the apps sign their own origins
(:func:`tripaulx.core.mobile.native_origins`), and only those are accepted
there.

Challenges are stored in the Django cache between "begin" and "complete".
With more than one worker process, production **must** use a shared cache
(Redis): ``LocMemCache`` is per process, so "complete" could land on a
worker that never saw the challenge.
"""

from __future__ import annotations

from django.core.cache import cache
from django.http import HttpRequest
from django.http.request import split_domain_port
from webauthn.helpers.structs import UserVerificationRequirement

from tripaulx.core import mobile
from tripaulx.core.conf import app_settings as core_settings

from ...conf import app_settings

REGISTRATION_PREFIX = "tpsdk:webauthn:reg:"
AUTHENTICATION_PREFIX = "tpsdk:webauthn:auth:"


def rp_id_for(request: HttpRequest) -> str:
    """Return the RP ID: the setting when set, else the host without port.

    ``get_host()`` was already validated against ``ALLOWED_HOSTS``.
    """
    if app_settings.WEBAUTHN_RP_ID:
        return app_settings.WEBAUTHN_RP_ID
    domain, _port = split_domain_port(request.get_host())
    return domain


def rp_name() -> str:
    """Return the RP name shown by the browser (default ``APP_NAME``)."""
    return app_settings.WEBAUTHN_RP_NAME or core_settings.APP_NAME


def user_verification() -> UserVerificationRequirement:
    """Return the user verification to ask for (``WEBAUTHN_REQUIRE_UV``)."""
    if uv_required():
        return UserVerificationRequirement.REQUIRED
    return UserVerificationRequirement.PREFERRED


def uv_required() -> bool:
    """Whether every ceremony must prove user verification."""
    return bool(app_settings.WEBAUTHN_REQUIRE_UV)


def expected_origins_for(request: HttpRequest, rp_id: str | None = None) -> list[str]:
    """Return the accepted origins: the request's own, then the extras.

    On a native route, the origins the apps sign for ``rp_id`` (default: the
    request's RP ID) instead.
    """
    from ..sessions.client import is_native

    if is_native(request):
        return mobile.native_origins(rp_id or rp_id_for(request))
    own = f"{request.scheme}://{request.get_host()}"
    extras = [origin for origin in app_settings.WEBAUTHN_ORIGINS if origin != own]
    return [own, *extras]


def store_challenge(key: str, challenge_b64: str) -> None:
    """Keep a challenge until it is used or expires."""
    cache.set(key, challenge_b64, app_settings.WEBAUTHN_CHALLENGE_TTL)


def pop_challenge(key: str) -> str | None:
    """Return and forget a challenge (each one is single-use).

    Of two concurrent callers that both read the value, only the one whose
    ``delete`` removed the key gets it: ``cache.delete`` reports whether the
    key existed (Redis, LocMem and the database cache all honour it).
    """
    value = cache.get(key)
    if value is None or not cache.delete(key):
        return None
    return value
