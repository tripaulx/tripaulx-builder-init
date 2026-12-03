"""PartnerSeat: a partner member's personal account inside a client workspace.

The account itself is a user of the client schema. This row, in the public
schema, is the link: which member of the partner (``member_id``, in the
partner schema) holds which account of the client (``user_id``, in the client
schema), who granted it and when it was revoked. Users are per schema, so both
are stored as text next to the e-mail.

The e-mails are encrypted with the platform key. ``email_index`` (global
pepper) finds the seats of one person and keeps one active seat per client.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import (
    BlindIndexField,
    PersonalEmailField,
    PersonalTextField,
)


class PartnerSeat(models.Model):
    """One person of the partner, in one client workspace."""

    client = models.ForeignKey(
        "tpsdk_partners.PartnerClient",
        on_delete=models.CASCADE,
        related_name="seats",
        verbose_name=_("client workspace"),
    )
    email = PersonalEmailField(_("e-mail"), scope="platform", index="email_index")
    email_index = BlindIndexField(source="email", purpose="email", scope="platform")
    member_id = models.CharField(
        _("member id"), max_length=64, help_text=_("User id in the partner schema.")
    )
    user_id = models.CharField(
        _("user id"), max_length=64, help_text=_("User id in the client schema.")
    )
    role = models.CharField(_("role"), max_length=16)
    granted_by_email = PersonalTextField(
        _("granted by"), max_length=254, blank=True, scope="platform"
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    revoked_by_email = PersonalTextField(
        _("revoked by"), max_length=254, blank=True, scope="platform"
    )

    class Meta:
        verbose_name = _("seat")
        verbose_name_plural = _("seats")
        ordering = ("created_at", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=["client", "email_index"],
                # ``<> ''``: rows not indexed yet (before the backfill) pass.
                condition=models.Q(revoked_at__isnull=True) & ~models.Q(email_index=""),
                name="tpsdk_partners_one_active_seat",
            )
        ]

    def __str__(self) -> str:
        return f"{self.email} @ {self.client.workspace}"

    @property
    def is_active(self) -> bool:
        """Whether the seat still gives access."""
        return self.revoked_at is None
