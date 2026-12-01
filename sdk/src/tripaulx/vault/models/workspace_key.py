"""WorkspaceKey: one version of a workspace's data key and search pepper.

Both secrets are stored wrapped (AES-256-GCM) by the master key of the
environment, with the workspace schema and the version as associated data: a
wrapped key moved to another row does not unwrap. Rotation adds a version;
older versions stay to decrypt what they encrypted, and only the newest active
one encrypts.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class WorkspaceKey(models.Model):
    """A wrapped data key and pepper of one workspace, at one version."""

    workspace_schema = models.CharField(
        _("workspace schema"), max_length=63, db_index=True
    )
    version = models.PositiveIntegerField(_("version"))
    wrapped_key = models.BinaryField(_("wrapped data key"))
    wrapped_pepper = models.BinaryField(_("wrapped search pepper"))
    is_active = models.BooleanField(
        _("active"),
        default=True,
        help_text=_("Only the newest active version encrypts new values."),
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("workspace key")
        verbose_name_plural = _("workspace keys")
        ordering = ("workspace_schema", "-version")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace_schema", "version"],
                name="tpsdk_vault_one_key_per_version",
            )
        ]

    def __str__(self) -> str:
        return f"{self.workspace_schema} v{self.version}"
