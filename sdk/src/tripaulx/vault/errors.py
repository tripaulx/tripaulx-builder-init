"""Errors of the vault."""

from __future__ import annotations


class VaultError(Exception):
    """A value cannot be encrypted or decrypted here (wrong key or workspace).

    Never caught silently by the SDK: reading a field with the wrong key must
    fail loudly, not turn a secret into an empty value.
    """
