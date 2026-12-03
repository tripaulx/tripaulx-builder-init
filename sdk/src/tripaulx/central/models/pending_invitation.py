"""PendingInvitation: where an e-mail has an informative invitation waiting.

Invitations live in each workspace schema, encrypted with the workspace's
key and indexed with its pepper; the central login only knows an e-mail by
its **global** blind index. This row links the two: the global index of the
invited address, the workspace schema and the invitation id, plus the expiry
so expired rows are purged.

It is only a hint. Every read checks the invitation again inside its schema
(still pending, same e-mail, workspace active), so a stale row lists nothing
(see :mod:`..services.invitation_directory`). Like :class:`.EmailProof`, it
keeps no address and no soft delete.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class PendingInvitation(models.Model):
    """An invitation waiting in ``workspace_schema`` for the e-mail of the index."""

    workspace_schema = models.CharField(_("workspace schema"), max_length=63)
    invitation_id = models.CharField(
        _("invitation id"),
        max_length=64,
        help_text=_("Primary key of the invitation inside that workspace schema."),
    )
    email_index = models.CharField(
        _("e-mail index"),
        max_length=64,
        db_index=True,
        help_text=_("Global blind index of the invited address."),
    )
    expires_at = models.DateTimeField(_("expires at"), db_index=True)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("pending invitation")
        verbose_name_plural = _("pending invitations")
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace_schema", "invitation_id"],
                name="tpsdk_central_invitation_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.workspace_schema}:{self.invitation_id}"
