"""iOS push: Apple Push Notification service, token-based, over HTTP/2.

Needs ``tripaulx-sdk[push]`` (httpx with HTTP/2) and ``APNS_KEY``,
``APNS_KEY_ID``, ``APNS_TEAM_ID`` and ``APNS_TOPIC``. No third-party SDK is
needed in the app.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from django.core.cache import cache
import jwt

from ...conf import app_settings
from ...models.choices import PushEnvironment
from .base import TIMEOUT, PushMessage, PushResult, secret_text

logger = logging.getLogger(__name__)

HOSTS = {
    PushEnvironment.PRODUCTION: "https://api.push.apple.com",
    PushEnvironment.SANDBOX: "https://api.sandbox.push.apple.com",
}
#: Apple refuses a token older than an hour, and one renewed too often.
TOKEN_SECONDS = 45 * 60
#: Not ``DeviceTokenNotForTopic``: a wrong APNS_TOPIC must not lose the devices.
GONE_REASONS = {"BadDeviceToken", "Unregistered"}


def _bearer() -> str:
    """Return the provider token, reused for 45 minutes across processes."""
    key_id, team = str(app_settings.APNS_KEY_ID), str(app_settings.APNS_TEAM_ID)
    slot = f"tpsdk:apns:{team}:{key_id}"
    if found := cache.get(slot):
        return str(found)
    token = jwt.encode(
        {"iss": team, "iat": int(time.time())},
        secret_text(app_settings.APNS_KEY, "-----BEGIN"),
        algorithm="ES256",
        headers={"kid": key_id},
    )
    cache.set(slot, token, TOKEN_SECONDS)
    return token


def body_of(message: PushMessage) -> dict[str, Any]:
    """Return the APNs payload of ``message``."""
    alert = {"title": message.title}
    if message.body:
        alert["body"] = message.body
    aps = {
        "alert": alert,
        "sound": "default",
        "badge": message.badge,
        "thread-id": message.kind,
    }
    return {"aps": aps, **message.payload()}


def _post(url: str, headers: dict[str, str], body: dict[str, Any]) -> tuple[int, str]:
    """POST over HTTP/2; return the status and Apple's reason."""
    import httpx

    with httpx.Client(http2=True, timeout=TIMEOUT) as client:
        response = client.post(url, headers=headers, json=body)
    if response.status_code == 200:
        return 200, ""
    try:
        return response.status_code, str(response.json().get("reason", ""))
    except ValueError:
        return response.status_code, ""


class ApnsProvider:
    """Sends to iOS devices."""

    def configured(self) -> bool:
        """Whether the key, its id, the team and the topic are all set."""
        names = ("APNS_KEY", "APNS_KEY_ID", "APNS_TEAM_ID", "APNS_TOPIC")
        return all(getattr(app_settings, name) for name in names)

    def send(self, device: Any, message: PushMessage) -> PushResult:
        """Send one message; the token and the text are never logged."""
        headers = {
            "authorization": f"bearer {_bearer()}",
            "apns-topic": str(app_settings.APNS_TOPIC),
            "apns-push-type": "alert",
            "apns-priority": "10",
            "apns-id": message.id,
        }
        host = HOSTS[PushEnvironment(device.environment)]
        url = f"{host}/3/device/{device.token}"
        status, reason = _post(url, headers, body_of(message))
        if status == 200:
            return PushResult.SENT
        if status == 410 or reason in GONE_REASONS:
            return PushResult.GONE
        logger.warning("APNs refused a push message: HTTP %s %s", status, reason)
        return PushResult.FAILED
