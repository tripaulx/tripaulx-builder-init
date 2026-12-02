"""Brakes of the central login (cache counters, by e-mail and by IP).

Wrong passwords and failed passkeys share one counter per e-mail, so
switching between the two never adds attempts. Keys use a digest of the
e-mail, never the address. They are global on
purpose: there is one central login for the whole deploy. Like the DRF
throttles, they need a cache shared by every process to hold in production.
"""

from __future__ import annotations

import time

from django.core.cache import cache
from django.http import HttpRequest

from tripaulx.accounts.services.trusted_devices import client_ip

from ..conf import HOUR, app_settings
from .emails import email_key


def _bump(key: str, ttl: int) -> int:
    """Add one to a counter that expires after ``ttl`` and return it."""
    cache.add(key, 0, ttl)
    try:
        return int(cache.incr(key))
    except ValueError:
        # Expired between the add and the incr: start again at one.
        cache.set(key, 1, ttl)
        return 1


def _window() -> int:
    """Return the number of the current one-hour window."""
    return int(time.time()) // HOUR


def start_allowed(request: HttpRequest) -> bool:
    """Count a code request from this IP; say whether it still fits this hour."""
    key = f"tpsdk:central:starts:{client_ip(request) or 'unknown'}:{_window()}"
    return _bump(key, HOUR) <= app_settings.CENTRAL_STARTS_PER_IP_PER_HOUR


def unknown_send_allowed() -> bool:
    """Reserve one send of the hourly budget for addresses with no workspace."""
    limit = app_settings.CENTRAL_UNKNOWN_SENDS_PER_HOUR
    if limit <= 0:
        return False
    return _bump(f"tpsdk:central:unknown:{_window()}", HOUR) <= limit


def _password_key(email: str) -> str:
    return f"tpsdk:central:pwdfails:{email_key(email)}"


def password_locked(email: str) -> bool:
    """Whether ``email`` used up its failed unlocks (password or passkey)."""
    failures = int(cache.get(_password_key(email)) or 0)
    return failures >= app_settings.CENTRAL_PASSWORD_MAX_FAILURES


def register_password_failure(email: str) -> None:
    """Count one wrong password or failed passkey for ``email``."""
    _bump(_password_key(email), app_settings.CENTRAL_PASSWORD_WINDOW_SECONDS)


def clear_password_failures(email: str) -> None:
    """Forget the failed unlocks of ``email`` (one succeeded)."""
    cache.delete(_password_key(email))
