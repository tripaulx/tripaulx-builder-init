"""EmailProof: an account showed it reads the mailbox of its current e-mail.

Users live in each workspace schema and foreign keys cannot cross schemas, so
the row stores ``(workspace_schema, user_id)``, which together identify the
account where the proof happened. It keeps the e-mail that was proven and
reads compare it with the account's current e-mail: changing the e-mail makes
the proof stale with no hook at all.

These rows are not ``BaseModel``: they are security records, replaced in
place, with no soft delete.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class EmailProof(models.Model):
    """Latest proof of the mailbox by ``(workspace_schema, user_id)``."""

    workspace_schema = models.CharField(_("workspace schema"), max_length=63)
    user_id = models.CharField(
        _("user id"),
        max_length=64,
        help_text=_("Primary key of the user inside that workspace schema."),
    )
    email = models.CharField(
        _("e-mail"),
        max_length=254,
        db_index=True,
        help_text=_("The proven address, normalized."),
    )
    via = models.CharField(_("proven by"), max_length=32)
    verified_at = models.DateTimeField(_("verified at"), default=timezone.now)

    class Meta:
        verbose_name = _("e-mail proof")
        verbose_name_plural = _("e-mail proofs")
        ordering = ("-verified_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace_schema", "user_id"],
                name="tpsdk_central_proof_account_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.workspace_schema}:{self.user_id}"
