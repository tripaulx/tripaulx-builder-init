"""Encrypt and decrypt personal values in a scope (workspace or platform).

A personal value is a vault ciphertext bound to the vault schema **and to
where it lives** (``context``, ``"<table>|<column>"`` for a model field):
``tv2.<version>.<body>``. Copied to another column, table or workspace, it
does not decrypt.

Writing always encrypts, even a value that looks like a ciphertext (a name
or an e-mail may start with ``tv1.``). Reading:

- a ``tv2`` ciphertext is decrypted with the context, or raises;
- a ``tv1`` ciphertext (bound to the schema only, like the secrets of
  ``EncryptedTextField``) raises: it was never written here by this field;
- anything else is a legacy clear value, before the backfill encrypted it,
  and comes back unchanged.
"""

from __future__ import annotations

from typing import Any

from ..services import cipher
from ..services.errors import VaultError
from .scope import AUTO, resolve


def is_ciphertext(value: Any) -> bool:
    """Whether ``value`` is a personal-data ciphertext (``tv2``)."""
    return cipher.is_bound(value)


def location(table: str, column: str) -> str:
    """Return the context of a value stored in ``table.column``."""
    return f"{table}|{column}"


def encrypt(
    value: str, scope: str = AUTO, connection: Any = None, *, context: str
) -> str:
    """Encrypt ``value`` bound to ``context`` (an empty value stays empty)."""
    if not value:
        return value
    return cipher.encrypt(value, schema=resolve(scope, connection), context=context)


def decrypt(
    value: str, scope: str = AUTO, connection: Any = None, *, context: str
) -> str:
    """Decrypt ``value``; a clear (legacy) value comes back unchanged.

    Raises:
        VaultError: a ciphertext that does not decrypt here (wrong key or
            context), or one that is not bound to a context at all.
    """
    if cipher.is_bound(value):
        where = resolve(scope, connection)
        return cipher.decrypt(value, schema=where, context=context)
    if cipher.is_ciphertext(value):
        raise VaultError("This value was not encrypted for this column.")
    return value
