"""An address outside the application that receives the new-request notice.

It only starts receiving after it is CONFIRMED: an admin adds it, a 3-digit
code goes to the address, and its owner passes the code back to whoever added
it. A typo (or an address that belongs to someone else) therefore never gets a
notice. The code is kept only as an HMAC, expires and has an attempt limit:
three digits are few, so the limit is what protects it.

This model does not inherit ``BaseModel``: rows are really deleted. With soft
delete the unique address of a removed row would block adding it again.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class NoticeEmail(models.Model):
    """An outside address, pending or confirmed."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(_("e-mail"), max_length=254, unique=True)
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, blank=True)
    code_hash = models.CharField(_("code hash"), max_length=64, blank=True)
    code_sent_at = models.DateTimeField(_("code sent at"), null=True, blank=True)
    code_expires_at = models.DateTimeField(_("code expires at"), null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(_("wrong attempts"), default=0)
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("added by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("notice e-mail")
        verbose_name_plural = _("notice e-mails")
        ordering = ["email"]

    def __str__(self) -> str:
        return self.email

    @property
    def confirmed(self) -> bool:
        """Whether the owner of the address confirmed the code."""
        return self.confirmed_at is not None
