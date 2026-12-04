"""The oldest app version each platform may still use (``NATIVE_MIN_VERSIONS``).

Versions compare by their leading dotted numbers (``2.10.1`` > ``2.9``;
``2.4.0 (311)`` is ``2.4.0``). A platform without a minimum is never refused.
With a minimum, an app that sends no version, or one with no number, is
refused too: it cannot prove it is new enough.
"""

from __future__ import annotations

import re
from typing import Any

from ...conf import app_settings
from ..errors import ClientUpdateRequired
from .client import ClientInfo

_NUMBERS = re.compile(r"^\s*v?(\d+(?:\.\d+)*)")


def parse(version: str) -> tuple[int, ...] | None:
    """Return the dotted numbers of ``version``, or ``None`` without any."""
    found = _NUMBERS.match(version or "")
    if found is None:
        return None
    return tuple(int(part) for part in found.group(1).split("."))


def minimums() -> dict[str, str]:
    """Return the configured minimum per platform (blank ones dropped)."""
    raw: dict[str, Any] = app_settings.NATIVE_MIN_VERSIONS or {}
    return {str(key): str(value) for key, value in raw.items() if value}


def _padded(numbers: tuple[int, ...], size: int) -> tuple[int, ...]:
    """Return ``numbers`` with zeros added up to ``size`` parts."""
    return numbers + (0,) * (size - len(numbers))


def check(client: ClientInfo) -> None:
    """Raise :class:`ClientUpdateRequired` for an app below its minimum."""
    minimum = minimums().get(str(client.client_kind))
    wanted = parse(minimum or "")
    if wanted is None:
        return
    found = parse(client.app_version)
    size = max(len(wanted), len(found or ()))
    if found is None or _padded(found, size) < _padded(wanted, size):
        raise ClientUpdateRequired(min_version=minimum)
