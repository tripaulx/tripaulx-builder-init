"""CentralCode: the e-mail code of the central login, stored as a hash.

A row exists for every address that asked for a code, whether or not it has
a workspace and whether or not the e-mail was actually sent: the answer of the
first step has the same shape for everyone. The row's id is the ticket the
client sends back with the code.

The address itself is not stored: only its global blind index
(``email_index``), which is all the rate limits and the code HMAC need.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class CentralCode(models.Model):
    """One code for one address; a newer code consumes the older ones."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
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
    code_hash = models.CharField(max_length=64)
    delivered = models.BooleanField(_("e-mail sent"), default=False)
    attempts = models.PositiveSmallIntegerField(_("wrong attempts"), default=0)
    created_at = models.DateTimeField(
        _("created at"), default=timezone.now, db_index=True
    )
    expires_at = models.DateTimeField(_("expires at"))
    consumed_at = models.DateTimeField(_("consumed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("central login code")
        verbose_name_plural = _("central login codes")
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"CentralCode({self.pk})"

    @property
    def is_active(self) -> bool:
        """Whether the code can still be typed."""
        return self.consumed_at is None and self.expires_at > timezone.now()
