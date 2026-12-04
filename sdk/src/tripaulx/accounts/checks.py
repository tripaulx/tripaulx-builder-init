"""System checks of :mod:`tripaulx.accounts`."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.checks import CheckMessage, Error, Info, Warning

#: Cache backends that live inside one process. (``DummyCache`` caches
#: nothing, so every request asks the database: slower, never stale.)
PER_PROCESS = ("django.core.cache.backends.locmem.LocMemCache",)
MESSAGE = (
    "The default cache is per process: a revoked session keeps working in the "
    "other processes for up to SESSION_STATE_CACHE_SECONDS."
)
HINT = "Use a shared cache in production, e.g. Redis (REDIS_URL)."


def shared_cache(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Report when revoked sessions would be known by one process only.

    A revocation writes the state of the session to the cache, so every
    process refuses its access tokens at once. A per-process cache only
    tells the process that revoked; the others find out from the database
    within ``SESSION_STATE_CACHE_SECONDS``. A warning when the native API is
    on (apps rely on "sign out this device"); otherwise a note, so a
    single-process deploy without Redis still passes ``check --deploy``.
    """
    from .conf import app_settings

    backend = settings.CACHES.get("default", {}).get("BACKEND", "")
    if backend not in PER_PROCESS:
        return []
    if app_settings.NATIVE_API_ENABLED:
        return [Warning(MESSAGE, hint=HINT, obj=backend, id="tripaulx.W002")]
    return [Info(MESSAGE, hint=HINT, obj=backend, id="tripaulx.I002")]


def invitation_settings(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Refuse an unknown ``INVITATION_MODE`` or a bad ``INVITATION_FIELDS``.

    A field that grants access (the role, staff flags, the e-mail...) or that
    the user model does not have is an error: the first access would fail.
    """
    from .services.invitations import modes

    return [
        Error(problem, obj="TRIPAULX", id="tripaulx.E003")
        for problem in modes.settings_problems()
    ]


def attestation_settings(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Warn when attestation is on but a platform cannot pass it.

    With ``ATTESTATION_MODE`` on, an app of a platform with no verifier, or
    Android without Play Integrity credentials, always fails (``enforce``
    refuses every sign-in of it).
    """
    from tripaulx.core import mobile

    from .conf import app_settings

    if str(app_settings.ATTESTATION_MODE or "off") == "off":
        return []
    found = []
    verifiers = app_settings.ATTESTATION_VERIFIERS or {}
    if not mobile.configured():
        found.append("ATTESTATION_MODE is on but MOBILE_APPS lists no app.")
    for platform, present in (
        ("ios", bool(mobile.ios_app_ids())),
        ("android", bool(mobile.android_apps())),
    ):
        if present and not verifiers.get(platform):
            found.append(f"No attestation verifier for {platform}.")
    if mobile.android_apps() and not app_settings.PLAY_INTEGRITY_CREDENTIALS:
        found.append("Android attestation needs PLAY_INTEGRITY_CREDENTIALS.")
    return [Warning(text, id="tripaulx.W003") for text in found]
