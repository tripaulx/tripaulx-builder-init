"""E-mails in the central login: one normalization, one global blind index.

The central tables live in the public schema and match one person across
workspaces, so they keep the **global** blind index of an address
(:func:`email_index`, global pepper ``PII_INDEX_PEPPER``), never the address.
The normalization rule lives in :mod:`tripaulx.vault.pii.normalize` and is
re-exported here.
"""

from __future__ import annotations

from django.utils.crypto import salted_hmac

from tripaulx.vault.pii import index as pii_index
from tripaulx.vault.pii.normalize import normalize_email
from tripaulx.vault.pii.scope import PLATFORM_SCOPE

__all__ = ["email_candidates", "email_index", "email_key", "matches", "normalize_email"]

PURPOSE = "email"


def email_index(email: str | None) -> str:
    """Return the global blind index of ``email`` (``""`` when empty)."""
    return pii_index.index(email, PURPOSE, PLATFORM_SCOPE)


def email_candidates(email: str | None) -> list[str]:
    """Return every global index ``email`` may be stored under (rotation)."""
    return pii_index.candidates(email, PURPOSE, PLATFORM_SCOPE)


def matches(stored_index: str, email: str | None) -> bool:
    """Whether ``stored_index`` is an index of ``email`` (any live pepper)."""
    return bool(stored_index) and stored_index in email_candidates(email)


def email_key(value: str) -> str:
    """Return a stable digest of an e-mail index, for cache keys and logs.

    Neither the address nor its index goes into a key or a log line.
    """
    return salted_hmac("tripaulx.central.email", value, algorithm="sha256").hexdigest()[
        :32
    ]
