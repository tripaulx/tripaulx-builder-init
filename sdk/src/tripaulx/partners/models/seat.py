"""PartnerSeat: a partner member's personal account inside a client workspace.

The account itself is a user of the client schema. This row, in the public
schema, is the link: which member of the partner (``member_id``, in the
partner schema) holds which account of the client (``user_id``, in the client
schema), who granted it and when it was revoked. Users are per schema, so both
are stored as text next to the e-mail.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class PartnerSeat(models.Model):
    """One person of the partner, in one client workspace."""

    client = models.ForeignKey(
        "tpsdk_partners.PartnerClient",
        on_delete=models.CASCADE,
        related_name="seats",
        verbose_name=_("client workspace"),
    )
    email = models.CharField(_("e-mail"), max_length=254, db_index=True)
    member_id = models.CharField(
        _("member id"), max_length=64, help_text=_("User id in the partner schema.")
    )
    user_id = models.CharField(
        _("user id"), max_length=64, help_text=_("User id in the client schema.")
    )
    role = models.CharField(_("role"), max_length=16)
    granted_by_email = models.CharField(_("granted by"), max_length=254, blank=True)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    revoked_by_email = models.CharField(_("revoked by"), max_length=254, blank=True)

    class Meta:
        verbose_name = _("seat")
        verbose_name_plural = _("seats")
        ordering = ("email",)
        constraints = [
            models.UniqueConstraint(
                fields=["client", "email"],
                condition=models.Q(revoked_at__isnull=True),
                name="tpsdk_partners_one_active_seat",
            )
        ]

    def __str__(self) -> str:
        return f"{self.email} @ {self.client.workspace}"

    @property
    def is_active(self) -> bool:
        """Whether the seat still gives access."""
        return self.revoked_at is None
