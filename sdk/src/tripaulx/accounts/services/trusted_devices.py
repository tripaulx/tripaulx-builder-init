"""Trusted-device tokens ("trust this device" skips the second factor).

The raw token is returned to the client once; only its sha256 is stored.
The label, IP and user agent are encrypted by the model fields.

A device is bound to where it was trusted: ``installation`` is the blind
index of a native app's installation id, empty for a browser. A token only
counts with the same installation, so a browser's token is useless in an app
and the other way round. Lookups take every index the installation may be
stored under (``ClientInfo.installations``: a global pepper rotation).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
import secrets
from typing import Any

from django.db import DatabaseError, transaction
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone

from tripaulx.vault.pii.network import client_ip

from ..conf import app_settings
from ..models import TrustedDevice

__all__ = [
    "active_devices",
    "client_ip",
    "find_valid_device",
    "issue_token",
    "max_age",
    "revoke_device",
    "revoke_devices",
    "revoke_installation",
    "touch",
]


def max_age() -> int:
    """Lifetime of a trusted-device token, in seconds."""
    return int(app_settings.TRUSTED_DEVICE_MAX_AGE)


def issue_token(
    user: Any,
    request: HttpRequest | None = None,
    label: str = "",
    installation: str = "",
) -> str | None:
    """Trust the current device and return its raw token.

    Fail-safe: on a database error it returns ``None`` and the login goes on
    (the user only misses the shortcut).
    """
    token = secrets.token_urlsafe(32)
    agent = request.META.get("HTTP_USER_AGENT", "") if request is not None else ""
    try:
        with transaction.atomic():
            TrustedDevice.objects.create(
                user=user,
                token_hash=TrustedDevice.hash_token(token),
                device_label=(label or "")[:120],
                ip_address=client_ip(request),
                user_agent=agent or "",
                installation=installation,
                expires_at=timezone.now() + timedelta(seconds=max_age()),
            )
    except DatabaseError:
        return None
    return token


def _keys(installation: str | Sequence[str]) -> list[str]:
    """Return the installation indexes to match (one, or several)."""
    return [installation] if isinstance(installation, str) else list(installation)


def find_valid_device(
    user: Any, token: str, installation: str | Sequence[str] = ""
) -> TrustedDevice | None:
    """Return the valid device of ``user`` for ``token`` here, or ``None``."""
    if not token:
        return None
    device = TrustedDevice.objects.filter(
        token_hash=TrustedDevice.hash_token(token),
        user=user,
        installation__in=_keys(installation),
        is_active=True,
    ).first()
    if device is None or not device.is_valid:
        return None
    return device


def touch(device: TrustedDevice) -> None:
    """Record that the device was just used."""
    device.last_used_at = timezone.now()
    device.save(update_fields=["last_used_at", "updated_at"])


def active_devices(user: Any) -> QuerySet[TrustedDevice]:
    """Return the user's active, unexpired devices, newest first."""
    return TrustedDevice.objects.filter(
        user=user, is_active=True, expires_at__gt=timezone.now()
    )


def revoke_device(user: Any, pk: Any) -> bool:
    """Revoke one of the user's devices; return whether one was revoked."""
    return bool(
        TrustedDevice.objects.filter(user=user, pk=pk, is_active=True).update(
            is_active=False, updated_at=timezone.now()
        )
    )


def revoke_devices(user: Any) -> int:
    """Revoke every trusted device of the user; return how many."""
    return TrustedDevice.objects.filter(user=user, is_active=True).update(
        is_active=False, updated_at=timezone.now()
    )


def revoke_installation(user: Any, installation: str | Sequence[str]) -> int:
    """Revoke the devices of ``user`` trusted in one app installation."""
    keys = [key for key in _keys(installation) if key]
    if not keys:
        return 0
    return TrustedDevice.objects.filter(
        user=user, installation__in=keys, is_active=True
    ).update(is_active=False, updated_at=timezone.now())
