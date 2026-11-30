"""Who receives the new-request notice: chosen users plus outside addresses.

An outside address only receives when it is CONFIRMED (code) and its domain is
in ``trusted_domains``. The domain is checked again here, not only when the
address is added, so removing a domain stops its e-mails at once.
"""

from __future__ import annotations

import re

from ..models import BacklogSettings, NoticeEmail

#: Labels of 1-63 characters (letters, digits, inner hyphens), alphabetic TLD.
_DOMAIN = re.compile(
    r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)


def normalize_domain(value: str) -> str | None:
    """``" @Example.COM "`` becomes ``"example.com"``; invalid gives ``None``."""
    domain = (value or "").strip().lower().lstrip("@").rstrip(".")
    return domain if _DOMAIN.match(domain) else None


def email_domain(email: str) -> str:
    """Return the lowercase domain of ``email`` (empty without an ``@``)."""
    return email.rsplit("@", 1)[-1].strip().lower() if "@" in email else ""


def new_item_recipients(settings: BacklogSettings | None = None) -> list[str]:
    """E-mails for the new-request notice, without repeats (case-insensitive)."""
    settings = settings or BacklogSettings.load()
    users = (
        settings.notified_users.filter(is_active=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )
    trusted = set(settings.trusted_domains or [])
    outside = [
        email
        for email in NoticeEmail.objects.filter(confirmed_at__isnull=False).values_list(
            "email", flat=True
        )
        if email_domain(email) in trusted
    ]
    seen: set[str] = set()
    recipients: list[str] = []
    for email in [*users, *outside]:
        key = email.strip().lower()
        if key and key not in seen:
            seen.add(key)
            recipients.append(email.strip())
    return recipients
