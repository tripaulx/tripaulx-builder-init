"""Brakes of the central login (cache counters, by e-mail and by IP).

Wrong passwords and failed passkeys share one counter per e-mail, so
switching between the two never adds attempts. Keys use a digest of the
e-mail's global index and of the IP, never the address itself. They are global on
purpose: there is one central login for the whole deploy. Like the DRF
throttles, they need a cache shared by every process to hold in production.
"""

from __future__ import annotations

import time

from django.core.cache import cache
from django.http import HttpRequest

from tripaulx.vault.pii.network import client_ip, ip_key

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


def window_left() -> int:
    """Return the seconds until the current one-hour window ends."""
    return HOUR - int(time.time()) % HOUR


def start_allowed(request: HttpRequest) -> bool:
    """Count a code request from this IP; say whether it still fits this hour."""
    key = f"tpsdk:central:starts:{ip_key(client_ip(request))}:{_window()}"
    return _bump(key, HOUR) <= app_settings.CENTRAL_STARTS_PER_IP_PER_HOUR


def unknown_send_allowed() -> bool:
    """Reserve one send of the hourly budget for addresses with no workspace."""
    limit = app_settings.CENTRAL_UNKNOWN_SENDS_PER_HOUR
    if limit <= 0:
        return False
    return _bump(f"tpsdk:central:unknown:{_window()}", HOUR) <= limit


def _password_key(email: str) -> str:
    return f"tpsdk:central:pwdfails:{email_key(email)}"


def _since_key(email: str) -> str:
    return f"{_password_key(email)}:since"


def password_locked(email: str) -> bool:
    """Whether ``email`` used up its failed unlocks (password or passkey)."""
    failures = int(cache.get(_password_key(email)) or 0)
    return failures >= app_settings.CENTRAL_PASSWORD_MAX_FAILURES


def register_password_failure(email: str) -> None:
    """Count one wrong password or failed passkey for ``email``."""
    window = app_settings.CENTRAL_PASSWORD_WINDOW_SECONDS
    cache.add(_since_key(email), time.time(), window)
    _bump(_password_key(email), window)


def password_retry_after(email: str) -> int:
    """Return the seconds until the failed unlocks of ``email`` are forgotten.

    The counter expires a window after its first failure; that moment is kept
    next to it, so the answer is exact rather than a whole window.
    """
    window = int(app_settings.CENTRAL_PASSWORD_WINDOW_SECONDS)
    since = cache.get(_since_key(email))
    if since is None:
        return window
    return max(1, min(window, int(float(since) + window - time.time()) + 1))


def clear_password_failures(email: str) -> None:
    """Forget the failed unlocks of ``email`` (one succeeded)."""
    cache.delete_many([_password_key(email), _since_key(email)])
