"""Android push: Firebase Cloud Messaging, HTTP v1 API.

Needs ``tripaulx-sdk[push]`` (google-auth) and ``FCM_CREDENTIALS``.
"""

from __future__ import annotations

import functools
import json
import logging
from typing import Any

from ...conf import app_settings
from .base import TIMEOUT, PushMessage, PushResult, secret_text

logger = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
URL = "https://fcm.googleapis.com/v1/projects/{project}/messages:send"
#: Android channel the app creates to show these messages.
CHANNEL_ID = "default"


@functools.lru_cache(maxsize=2)
def _session(raw: str) -> tuple[Any, str]:
    """Return an authorized HTTP session and the project id (cached tokens)."""
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    info = json.loads(secret_text(raw, "{"))
    creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    return AuthorizedSession(creds), str(info["project_id"])


def body_of(token: str, message: PushMessage) -> dict[str, Any]:
    """Return the FCM request body of ``message``."""
    shown = {"title": message.title}
    if message.body:
        shown["body"] = message.body
    return {
        "message": {
            "token": token,
            "notification": shown,
            "data": message.payload(),
            "android": {
                "priority": "HIGH",
                "notification": {"channel_id": CHANNEL_ID, "tag": message.id},
            },
        }
    }


def _is_gone(response: Any) -> bool:
    """Whether FCM says the token is dead (``UNREGISTERED``)."""
    try:
        details = response.json()["error"].get("details", [])
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    return any(item.get("errorCode") == "UNREGISTERED" for item in details)


class FcmProvider:
    """Sends to Android devices."""

    def configured(self) -> bool:
        """Whether the service account is set."""
        return bool(app_settings.FCM_CREDENTIALS)

    def send(self, device: Any, message: PushMessage) -> PushResult:
        """Send one message; the token and the text are never logged."""
        session, project = _session(str(app_settings.FCM_CREDENTIALS))
        response = session.post(
            URL.format(project=project),
            json=body_of(device.token, message),
            timeout=TIMEOUT,
        )
        if response.status_code == 200:
            return PushResult.SENT
        if _is_gone(response):
            return PushResult.GONE
        logger.warning("FCM refused a push message: HTTP %s", response.status_code)
        return PushResult.FAILED
