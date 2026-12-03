"""Encrypt, decrypt and blind-index values with the key of a workspace.

A ciphertext is ``<prefix>.<version>.<base64(nonce + ciphertext + tag)>``,
AES-256-GCM. Its associated data says where it may be opened:

- ``tv1``: the workspace schema only. It decrypts in the workspace that wrote
  it, whatever row or column it is copied to (the secrets of
  :class:`~tripaulx.vault.fields.EncryptedTextField`);
- ``tv2``: the schema **and a context** (``"<table>|<column>"`` for personal
  data). A value copied to another column, table or workspace does not
  decrypt, and a ``tv1`` value is refused where a context is expected.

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
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.db import connection

from . import keyring
from .errors import VaultError

PREFIX = "tv1"
BOUND_PREFIX = "tv2"
NONCE_SIZE = 12

#: A whole ciphertext: prefix, key version, base64url body (never ``@`` or
#: spaces, so an e-mail or a name that starts with ``tv1.`` is not one).
_BODY = r"[0-9]+\.[A-Za-z0-9_-]{38,}=*"
_TOKEN = re.compile(rf"^(?:{PREFIX}|{BOUND_PREFIX})\.{_BODY}$")
_BOUND = re.compile(rf"^{BOUND_PREFIX}\.{_BODY}$")
#: The same test for a context-bound ciphertext, as a PostgreSQL ``~`` pattern.
BOUND_SQL_PATTERN = rf"^{BOUND_PREFIX}\.{_BODY}$"


def _schema(schema: str | None) -> str:
    return str(schema or connection.schema_name)


def _aad(where: str, context: str | None) -> bytes:
    return (where if context is None else f"{where}|{context}").encode()


def is_ciphertext(value: str) -> bool:
    """Whether ``value`` is shaped like a vault ciphertext (``tv1`` or ``tv2``)."""
    return isinstance(value, str) and bool(_TOKEN.match(value))


def is_bound(value: str) -> bool:
    """Whether ``value`` is shaped like a context-bound (``tv2``) ciphertext."""
    return isinstance(value, str) and bool(_BOUND.match(value))


def encrypt(value: str, schema: str | None = None, context: str | None = None) -> str:
    """Encrypt ``value`` for the workspace; an empty value stays empty.

    With ``context`` the ciphertext is ``tv2`` and only decrypts with the
    same context; without it, ``tv1``.
    """
    if not value:
        return ""
    where = _schema(schema)
    keys = keyring.active(where)
    nonce = os.urandom(NONCE_SIZE)
    sealed = AESGCM(keys.data_key).encrypt(nonce, value.encode(), _aad(where, context))
    body = base64.urlsafe_b64encode(nonce + sealed).decode()
    prefix = PREFIX if context is None else BOUND_PREFIX
    return f"{prefix}.{keys.version}.{body}"


def decrypt(token: str, schema: str | None = None, context: str | None = None) -> str:
    """Decrypt ``token`` written in the workspace; raise :class:`VaultError`.

    An empty token is an empty value. Anything else that does not decrypt
    (another workspace or context, a ``tv1`` token where a context is given,
    a forged or truncated token) raises: a secret never silently becomes
    "not set".
    """
    if not token:
        return ""
    where = _schema(schema)
    expected = PREFIX if context is None else BOUND_PREFIX
    try:
        prefix, number, body = token.split(".", 2)
        if prefix != expected:
            raise ValueError(prefix)
        raw = base64.urlsafe_b64decode(body)
        keys = keyring.version(where, int(number))
        plain = AESGCM(keys.data_key).decrypt(
            raw[:NONCE_SIZE], raw[NONCE_SIZE:], _aad(where, context)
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
