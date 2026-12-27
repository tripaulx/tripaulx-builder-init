"""NotificationPreference: a channel a person turned on or off for a kind."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel

from .choices import Channel
from .notification import KIND_MAX


class NotificationPreference(BaseModel):
    """An explicit choice; without a row the default of the kind applies."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preferences",
        verbose_name=_("user"),
    )
    kind = models.CharField(_("kind"), max_length=KIND_MAX)
    channel = models.CharField(_("channel"), max_length=16, choices=Channel.choices)
    enabled = models.BooleanField(_("enabled"))

    class Meta:
        verbose_name = _("notification preference")
        verbose_name_plural = _("notification preferences")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "kind", "channel"], name="tpsdk_notifpref_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind} · {self.channel} · {self.enabled}"
