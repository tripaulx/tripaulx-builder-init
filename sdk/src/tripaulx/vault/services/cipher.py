"""Encrypt, decrypt and blind-index values with the key of a workspace.

A ciphertext is ``tv1.<version>.<base64(nonce + ciphertext + tag)>``. It is
AES-256-GCM with the workspace schema as associated data, so it only
decrypts in the workspace that wrote it, whatever row it is copied to.

A blind index is an HMAC-SHA256 of the normalized value under the
workspace's pepper: equal values give equal indexes inside one workspace, and
nothing can be learned or matched across workspaces.

``schema`` defaults to the schema of the connection: inside a request of a
workspace, the right key is picked without being named.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.db import connection

from . import keyring
from .errors import VaultError

PREFIX = "tv1"
NONCE_SIZE = 12


def _schema(schema: str | None) -> str:
    return str(schema or connection.schema_name)


def is_ciphertext(value: str) -> bool:
    """Whether ``value`` looks like a vault ciphertext."""
    return isinstance(value, str) and value.startswith(f"{PREFIX}.")


def encrypt(value: str, schema: str | None = None) -> str:
    """Encrypt ``value`` for the workspace; an empty value stays empty."""
    if not value:
        return ""
    where = _schema(schema)
    keys = keyring.active(where)
    nonce = os.urandom(NONCE_SIZE)
    sealed = AESGCM(keys.data_key).encrypt(nonce, value.encode(), where.encode())
    body = base64.urlsafe_b64encode(nonce + sealed).decode()
    return f"{PREFIX}.{keys.version}.{body}"


def decrypt(token: str, schema: str | None = None) -> str:
    """Decrypt ``token`` written in the workspace; raise :class:`VaultError`.

    An empty token is an empty value. Anything else that does not decrypt
    (another workspace, a forged or truncated token) raises: a secret never
    silently becomes "not set".
    """
    if not token:
        return ""
    where = _schema(schema)
    try:
        prefix, number, body = token.split(".", 2)
        if prefix != PREFIX:
            raise ValueError(prefix)
        raw = base64.urlsafe_b64decode(body)
        keys = keyring.version(where, int(number))
        plain = AESGCM(keys.data_key).decrypt(
            raw[:NONCE_SIZE], raw[NONCE_SIZE:], where.encode()
        )
    except VaultError:
        raise
    except (ValueError, binascii.Error, Exception) as exc:  # noqa: BLE001
        raise VaultError("This value does not decrypt in this workspace.") from exc
    return plain.decode()


def blind_index(value: str, schema: str | None = None) -> str:
    """Return the blind index of ``value`` (normalize it first); ``""`` if empty."""
    if not value:
        return ""
    keys = keyring.active(_schema(schema))
    return hmac.new(keys.pepper, value.encode(), hashlib.sha256).hexdigest()
