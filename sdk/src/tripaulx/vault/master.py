"""The master key of the environment, and wrapping with it.

This module imports no model, so settings may import
:func:`validate_master_key` (the template's ``prod.py`` does).

Wrapping is AES-256-GCM: 12-byte nonce, then ciphertext and tag. The
associated data names the row (``schema:version:part``), so a wrapped secret
only unwraps where it was written.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .conf import app_settings
from .errors import VaultError

KEY_SIZE = 32
NONCE_SIZE = 12


def generate_master_key() -> str:
    """Return a new random master key, base64-encoded for the environment."""
    return base64.urlsafe_b64encode(os.urandom(KEY_SIZE)).decode()


def decode(raw: str) -> bytes:
    """Decode a configured key, refusing anything but 32 bytes of base64."""
    try:
        key = base64.urlsafe_b64decode(raw)
    except (binascii.Error, ValueError) as exc:
        raise ImproperlyConfigured("VAULT_MASTER_KEY is not valid base64.") from exc
    if len(key) != KEY_SIZE:
        raise ImproperlyConfigured("VAULT_MASTER_KEY must be 32 bytes long.")
    return key


def validate_master_key(raw: str | None) -> None:
    """Raise ``ImproperlyConfigured`` unless ``raw`` is a usable master key."""
    if not raw:
        raise ImproperlyConfigured(
            "VAULT_MASTER_KEY is not set. Generate one with "
            "`manage.py generate_vault_key`."
        )
    decode(raw)


def current() -> bytes:
    """Return the master key that wraps new secrets."""
    raw = app_settings.VAULT_MASTER_KEY
    if raw:
        return decode(raw)
    return hashlib.sha256(f"vault:{settings.SECRET_KEY}".encode()).digest()


def candidates() -> list[bytes]:
    """Return the current master key followed by the previous ones."""
    return [
        current(),
        *(decode(raw) for raw in app_settings.VAULT_PREVIOUS_MASTER_KEYS),
    ]


def wrap(secret: bytes, label: str, key: bytes | None = None) -> bytes:
    """Wrap ``secret`` under the master key, bound to ``label``."""
    nonce = os.urandom(NONCE_SIZE)
    return nonce + AESGCM(key or current()).encrypt(nonce, secret, label.encode())


def unwrap(blob: bytes, label: str) -> tuple[bytes, bool]:
    """Unwrap ``blob``; return the secret and whether a previous key was used."""
    data = bytes(blob)
    for position, key in enumerate(candidates()):
        try:
            secret = AESGCM(key).decrypt(
                data[:NONCE_SIZE], data[NONCE_SIZE:], label.encode()
            )
        except Exception:  # noqa: BLE001 - InvalidTag: try the next key
            continue
        return secret, position > 0
    raise VaultError("No master key unwraps this workspace key.")
