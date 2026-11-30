"""WorkspaceEvent: an append-only trail of what was done to a workspace.

It lives in the public schema and keeps the schema name next to the foreign
key, so the trail outlives the workspace. Whoever acted is stored as text (an
e-mail and the schema their account lives in), because users are per schema
and a foreign key cannot cross schemas.

Rows are only ever inserted. They are not ``BaseModel``: there is no soft
delete and nothing edits them.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class WorkspaceEvent(models.Model):
    """One thing that happened to one workspace, and who did it."""

    workspace = models.ForeignKey(
        "tpsdk_tenants.Workspace",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
        verbose_name=_("workspace"),
    )
    workspace_schema = models.CharField(
        _("workspace schema"), max_length=63, db_index=True
    )
    action = models.CharField(_("action"), max_length=48, db_index=True)
    detail = models.JSONField(_("detail"), default=dict, blank=True)
    actor_email = models.CharField(_("actor e-mail"), max_length=254, blank=True)
    actor_schema = models.CharField(
        _("actor schema"),
        max_length=63,
        blank=True,
        help_text=_("Schema where the actor's account lives."),
    )
    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    created_at = models.DateTimeField(
        _("created at"), default=timezone.now, db_index=True
    )

    class Meta:
        verbose_name = _("workspace event")
        verbose_name_plural = _("workspace events")
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.workspace_schema}: {self.action}"
