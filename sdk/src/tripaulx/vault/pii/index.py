"""Blind indexes of personal values: find a row without decrypting it.

``HMAC-SHA256(pepper, purpose || 0x1F || normalized)``, hex (64 chars). The
purpose keeps namespaces apart: one string indexed as an e-mail and as a tax
id gives unrelated values. The pepper is the workspace's (vault) or, in the
platform scope, the global one of the environment (see :mod:`.scope`).
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from . import normalize, peppers
from .scope import AUTO, is_platform, resolve

SEPARATOR = b"\x1f"
LENGTH = 64


def _digest(pepper: bytes, purpose: str, normalized: str) -> str:
    message = purpose.encode() + SEPARATOR + normalized.encode()
    return hmac.new(pepper, message, hashlib.sha256).hexdigest()


def _peppers(where: str) -> list[bytes]:
    """Return the peppers of ``where``, the one that writes first."""
    if is_platform(where):
        return peppers.candidates()
    from ..services import keyring

    return [keyring.active(where).pepper]


def index(
    value: str | None, purpose: str, scope: str = AUTO, connection: Any = None
) -> str:
    """Return the blind index of ``value`` for ``purpose``; ``""`` if empty."""
    normalized = normalize.for_purpose(purpose, value)
    if not normalized:
        return ""
    where = resolve(scope, connection)
    return _digest(_peppers(where)[0], purpose, normalized)


def candidates(
    value: str | None, purpose: str, scope: str = AUTO, connection: Any = None
) -> list[str]:
    """Return every index ``value`` may be stored under (current pepper first).

    In the platform scope that includes the previous global peppers, so a
    lookup still finds rows written before a rotation.
    """
    normalized = normalize.for_purpose(purpose, value)
    if not normalized:
        return []
    where = resolve(scope, connection)
    found = (_digest(p, purpose, normalized) for p in _peppers(where))
    return list(dict.fromkeys(found))
