"""An address outside the application that receives the new-request notice.

It only starts receiving after it is CONFIRMED: an admin adds it, a 3-digit
code goes to the address, and its owner passes the code back to whoever added
it. A typo (or an address that belongs to someone else) therefore never gets a
notice. The code is kept only as an HMAC, expires and has an attempt limit:
three digits are few, so the limit is what protects it.

This model does not inherit ``BaseModel``: rows are really deleted. With soft
delete the unique address of a removed row would block adding it again.

The address is encrypted with the key of the workspace. ``email_index`` keeps
it unique and findable; ``email_domain_index`` finds the addresses of a domain
(removing a trusted domain removes them).
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import BlindIndexField, PersonalEmailField


class NoticeEmail(models.Model):
    """An outside address, pending or confirmed."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = PersonalEmailField(_("e-mail"), index="email_index")
    email_index = BlindIndexField(source="email", purpose="email", db_index=False)
    email_domain_index = BlindIndexField(source="email", purpose="email_domain")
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
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["email_index"],
                condition=~models.Q(email_index=""),
                name="tpsdk_backlog_notice_email_uniq",
            )
        ]

    def __str__(self) -> str:
        return self.email

    @property
    def confirmed(self) -> bool:
        """Whether the owner of the address confirmed the code."""
        return self.confirmed_at is not None
