"""How long tokens and sessions live, per channel.

- Access token: ``SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]`` on the web,
  ``SESSION_NATIVE_ACCESS_SECONDS`` in native apps.
- Refresh token (idle expiry): ``SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]``,
  ``SESSION_NATIVE_IDLE_SECONDS``.
- Session (absolute maximum): ``SESSION_WEB_MAX_AGE``,
  ``SESSION_NATIVE_MAX_AGE``.
- Grace of the previous refresh token: ``SESSION_REUSE_GRACE_SECONDS``
  (``"web"``, ``"native"``).
"""

from __future__ import annotations

from datetime import timedelta

from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ...conf import app_settings
from ...models.auth_session import NATIVE, WEB

#: Grace windows when a project's setting leaves a channel out.
DEFAULT_GRACE = {WEB: 30, NATIVE: 60}


def _seconds(name: str) -> timedelta:
    """Return the ``TRIPAULX`` option ``name`` as a duration."""
    return timedelta(seconds=int(getattr(app_settings, name)))


def access(channel: str = WEB) -> timedelta:
    """Lifetime of an access token."""
    if channel == NATIVE:
        return _seconds("SESSION_NATIVE_ACCESS_SECONDS")
    return jwt_settings.ACCESS_TOKEN_LIFETIME


def idle(channel: str = WEB) -> timedelta:
    """Lifetime of a refresh token: a session unused this long ends."""
    if channel == NATIVE:
        return _seconds("SESSION_NATIVE_IDLE_SECONDS")
    return jwt_settings.REFRESH_TOKEN_LIFETIME


def max_age(channel: str = WEB) -> timedelta:
    """Absolute maximum age of a session."""
    if channel == NATIVE:
        return _seconds("SESSION_NATIVE_MAX_AGE")
    return _seconds("SESSION_WEB_MAX_AGE")


def grace(channel: str = WEB) -> timedelta:
    """Window in which the previous refresh token still gets an answer."""
    configured = dict(app_settings.SESSION_REUSE_GRACE_SECONDS or {})
    return timedelta(seconds=int(configured.get(channel, DEFAULT_GRACE[channel])))


def longest_access() -> timedelta:
    """Return the longest access lifetime of any channel (cache TTL)."""
    return max(access(WEB), access(NATIVE))
