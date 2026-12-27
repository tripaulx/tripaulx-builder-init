"""System checks of :mod:`tripaulx.notifications`."""

from __future__ import annotations

from importlib.util import find_spec
import json
from typing import Any

from django.core.checks import CheckMessage, Error

from .conf import app_settings

HINT = "See docs/notifications.md (push messages)."
APNS = ("APNS_KEY", "APNS_KEY_ID", "APNS_TEAM_ID", "APNS_TOPIC")


def _fcm_problems() -> list[str]:
    """Return why Android push could not work."""
    if not app_settings.FCM_CREDENTIALS:
        return []
    from .services.push.base import secret_text

    found = []
    if find_spec("google") is None or find_spec("google.auth") is None:
        found.append("FCM_CREDENTIALS needs tripaulx-sdk[push] (google-auth).")
    try:
        info = json.loads(secret_text(app_settings.FCM_CREDENTIALS, "{"))
        info["project_id"], info["private_key"]
    except (OSError, ValueError, KeyError, TypeError):
        found.append("FCM_CREDENTIALS is not a readable service account.")
    return found


def _apns_problems() -> list[str]:
    """Return why iOS push could not work."""
    missing = [name for name in APNS if not getattr(app_settings, name)]
    if len(missing) == len(APNS):
        return []
    found = []
    if missing:
        found.append(f"APNs is half configured: {', '.join(missing)} missing.")
    if find_spec("httpx") is None or find_spec("h2") is None:
        found.append("APNs needs tripaulx-sdk[push] (httpx with HTTP/2).")
    return found


def push_settings(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    """Refuse push credentials that could never send a message."""
    return [
        Error(problem, hint=HINT, obj="TRIPAULX", id="tripaulx.E009")
        for problem in (*_fcm_problems(), *_apns_problems())
    ]
