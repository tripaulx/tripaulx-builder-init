"""Which provider serves each platform (``PUSH_PROVIDERS``)."""

from __future__ import annotations

from django.utils.module_loading import import_string

from ...conf import app_settings
from .base import PushProvider


def provider_for(platform: str) -> PushProvider | None:
    """Return the configured provider of ``platform``, or ``None``."""
    path = (app_settings.PUSH_PROVIDERS or {}).get(platform)
    if not path:
        return None
    provider = import_string(path)()
    return provider if provider.configured() else None


def available() -> bool:
    """Whether some platform can receive push messages."""
    return any(provider_for(name) for name in app_settings.PUSH_PROVIDERS or {})
