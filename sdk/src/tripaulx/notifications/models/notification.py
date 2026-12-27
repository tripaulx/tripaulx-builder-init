"""Notification: something that happened and matters to one person."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel
from tripaulx.vault.pii.fields import PersonalTextField

from .choices import Tone

KIND_MAX = 64
KEY_MAX = 120
URL_MAX = 500


class Notification(BaseModel):
    """One notice of one person.

    ``title`` and ``body`` may name people or quote messages, so they are
    stored encrypted. ``data`` is NOT encrypted: ids and numbers only.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="inbox_notifications",
        verbose_name=_("user"),
    )
    # A slug of the registry (services.kinds): no choices, so declaring a new
    # kind needs no migration.
    kind = models.CharField(_("kind"), max_length=KIND_MAX)
    tone = models.CharField(
        _("tone"), max_length=16, choices=Tone.choices, default=Tone.INFO
    )
    title = PersonalTextField(_("title"))
    body = PersonalTextField(_("text"), blank=True)
    url = models.CharField(_("link"), max_length=URL_MAX, blank=True, default="")
    data = models.JSONField(_("data"), blank=True, default=dict)
    # Stable id of the event: the same one never notifies a person twice.
    key = models.CharField(_("event key"), max_length=KEY_MAX, blank=True, default="")
    read_at = models.DateTimeField(_("read at"), null=True, blank=True)
    emailed_at = models.DateTimeField(_("e-mailed at"), null=True, blank=True)
    pushed_at = models.DateTimeField(_("pushed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=["user", "-created_at"], name="tpsdk_notif_feed_idx"),
            models.Index(
                fields=["user"],
                condition=Q(read_at__isnull=True),
                name="tpsdk_notif_unread_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key"],
                condition=~Q(key=""),
                name="tpsdk_notif_key_uniq",
            )
        ]

    def __str__(self) -> str:
        """Return the kind and the id: never the text (personal data)."""
        return f"{self.kind} · {self.pk}"

    @property
    def read(self) -> bool:
        """Whether the person already read it."""
        return self.read_at is not None
