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
