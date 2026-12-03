"""Partner and the workspaces it operates.

Both rows point at workspaces and live in the public schema. They are plain
models, not ``BaseModel``: a partner is switched off with ``is_active``, and a
client row is never soft-deleted behind the back of the workspace it names.
Who created a client is kept encrypted (platform key) with a global index.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import BlindIndexField, PersonalTextField


class Partner(models.Model):
    """A workspace allowed to create and operate client workspaces."""

    workspace = models.OneToOneField(
        "tpsdk_tenants.Workspace",
        on_delete=models.CASCADE,
        related_name="partner",
        verbose_name=_("workspace"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("partner")
        verbose_name_plural = _("partners")
        ordering = ("workspace__name",)

    def __str__(self) -> str:
        return str(self.workspace)


class PartnerClient(models.Model):
    """A workspace operated by a partner; a workspace has at most one."""

    partner = models.ForeignKey(
        Partner,
        on_delete=models.PROTECT,
        related_name="clients",
        verbose_name=_("partner"),
    )
    workspace = models.OneToOneField(
        "tpsdk_tenants.Workspace",
        on_delete=models.CASCADE,
        related_name="operated_by",
        verbose_name=_("workspace"),
    )
    created_by_email = PersonalTextField(
        _("created by"),
        max_length=254,
        blank=True,
        scope="platform",
        index="created_by_email_index",
    )
    created_by_email_index = BlindIndexField(
        source="created_by_email", purpose="email", scope="platform"
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)

    class Meta:
        verbose_name = _("client workspace")
        verbose_name_plural = _("client workspaces")
        ordering = ("workspace__name",)

    def __str__(self) -> str:
        return f"{self.workspace} ← {self.partner}"
