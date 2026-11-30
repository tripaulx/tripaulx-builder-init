"""One normalization for e-mails, used on every side of a comparison."""

from __future__ import annotations

from django.utils.crypto import salted_hmac


def normalize_email(value: str | None) -> str:
    """Return the canonical form of an e-mail (trimmed, case folded)."""
    return (value or "").strip().casefold()


def email_key(email: str) -> str:
    """Return a stable digest of a normalized e-mail, for cache keys and logs.

    The address itself never goes into a key or a log line.
    """
    return salted_hmac("tripaulx.central.email", email, algorithm="sha256").hexdigest()[
        :32
    ]
