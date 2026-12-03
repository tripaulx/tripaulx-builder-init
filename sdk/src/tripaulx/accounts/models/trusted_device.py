"""Browsers trusted to skip the second factor at login.

The label, the IP and the user agent are personal data, encrypted with the
key of the workspace.
"""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel
from tripaulx.vault.pii.fields import PersonalIPField, PersonalTextField


class TrustedDevice(BaseModel):
    """A trusted device; only the sha256 of its token is stored.

    The raw token lives only on the client. A user may trust several
    devices (one per browser).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="trusted_devices",
        verbose_name=_("user"),
    )
    token_hash = models.CharField(_("token hash"), max_length=64, unique=True)
    device_label = PersonalTextField(_("device label"), max_length=120, blank=True)
    ip_address = PersonalIPField(_("IP address"))
    user_agent = PersonalTextField(_("user agent"), blank=True)
    expires_at = models.DateTimeField(_("expires at"), db_index=True)
    last_used_at = models.DateTimeField(_("last used at"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True, db_index=True)
    # Blind index of the native app installation; empty for a browser.
    installation = models.CharField(
        _("installation"),
        max_length=64,
        blank=True,
        default="",
        db_default="",
        db_index=True,
    )

    class Meta:
        verbose_name = _("trusted device")
        verbose_name_plural = _("trusted devices")
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "is_active"])]

    def __str__(self) -> str:
        return f"{self.device_label or self.pk} · {self.user_id}"

    @property
    def is_valid(self) -> bool:
        """Active and not expired."""
        return self.is_active and timezone.now() < self.expires_at

    @staticmethod
    def hash_token(token: str) -> str:
        """Return the sha256 (hex) of a raw token, used as the lookup key."""
        return hashlib.sha256(token.encode()).hexdigest()
