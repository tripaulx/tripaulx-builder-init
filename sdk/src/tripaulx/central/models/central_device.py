"""CentralDevice: a browser trusted to skip the e-mail code of the central login.

It replaces the code only. The password of each workspace is still asked,
because a new central session starts with nothing unlocked. The raw token
lives only on the client; the row is tied to the e-mail it was issued for,
through the e-mail's global blind index (the address is not stored). The IP
and the user agent are encrypted with the platform key.
"""

from __future__ import annotations

from datetime import timedelta
import secrets
from typing import Any

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import PersonalIPField, PersonalTextField

from .client import ClientFields
from .entry_pass import hash_token


class CentralDevice(ClientFields):
    """A trusted browser of one e-mail; only the hash of its token is stored."""

    token_hash = models.CharField(max_length=64, unique=True)
    email = models.CharField(
        _("e-mail"),
        max_length=254,
        blank=True,
        default="",
        help_text=_("No longer written: only the index is kept."),
    )
    email_index = models.CharField(
        _("e-mail index"),
        max_length=64,
        blank=True,
        default="",
        db_default="",
        db_index=True,
    )
    issued_ip = PersonalIPField(_("issued from"), scope="platform")
    user_agent = PersonalTextField(
        _("user agent"), max_length=255, blank=True, scope="platform"
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    expires_at = models.DateTimeField(_("expires at"), db_index=True)
    last_used_at = models.DateTimeField(_("last used at"), null=True, blank=True)

    class Meta:
        verbose_name = _("trusted browser")
        verbose_name_plural = _("trusted browsers")
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"CentralDevice({self.pk})"

    @classmethod
    def trust(cls, *, ttl: int, **fields: Any) -> str:
        """Create the device and return its raw token, never stored."""
        raw = secrets.token_urlsafe(32)
        now = timezone.now()
        cls.objects.create(
            token_hash=hash_token(raw),
            created_at=now,
            expires_at=now + timedelta(seconds=ttl),
            **fields,
        )
        return raw

    @classmethod
    def find(cls, raw: str, indexes: list[str]) -> CentralDevice | None:
        """Return the unexpired device of ``raw`` issued for one of ``indexes``.

        ``indexes`` are the candidate global indexes of the e-mail (the current
        pepper and the previous ones, during a rotation).
        """
        if not raw or not indexes:
            return None
        return cls.objects.filter(
            token_hash=hash_token(raw),
            email_index__in=indexes,
            expires_at__gt=timezone.now(),
        ).first()
