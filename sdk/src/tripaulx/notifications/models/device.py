"""PushDevice: where the push messages of one native session go."""

from __future__ import annotations

import hashlib

from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.accounts.models import AuthSession
from tripaulx.core.models import BaseModel
from tripaulx.vault.pii.fields import PersonalTextField

from .choices import PushEnvironment


class PushDevice(BaseModel):
    """The push token of a session; it goes away when the session ends.

    The token is encrypted (the server must send it to the provider) and
    found by its sha256.
    """

    session = models.OneToOneField(
        AuthSession,
        on_delete=models.CASCADE,
        related_name="push_device",
        verbose_name=_("session"),
    )
    platform = models.CharField(_("platform"), max_length=16)
    environment = models.CharField(
        _("environment"),
        max_length=16,
        choices=PushEnvironment.choices,
        default=PushEnvironment.PRODUCTION,
    )
    token = PersonalTextField(_("push token"))
    token_hash = models.CharField(_("token hash"), max_length=64, unique=True)

    class Meta:
        verbose_name = _("push device")
        verbose_name_plural = _("push devices")

    def __str__(self) -> str:
        return f"{self.platform} · {self.pk}"

    @staticmethod
    def hash_token(token: str) -> str:
        """Return the sha256 (hex) of a push token, its lookup key."""
        return hashlib.sha256(token.encode()).hexdigest()
