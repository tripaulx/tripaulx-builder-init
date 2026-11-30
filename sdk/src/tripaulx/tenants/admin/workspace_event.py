"""Admin of the audit trail: read-only, public schema only."""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.core.admin_scope import PublicSchemaAdmin

from ..models import WorkspaceEvent


@admin.register(WorkspaceEvent)
class WorkspaceEventAdmin(PublicSchemaAdmin, admin.ModelAdmin):
    """The trail can be read and searched; nothing in it can be changed."""

    list_display = (
        "created_at",
        "workspace_schema",
        "action",
        "actor_email",
        "actor_schema",
        "ip_address",
    )
    list_filter = ("action", "workspace_schema")
    search_fields = ("actor_email", "workspace_schema")
    date_hierarchy = "created_at"

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        """Never: events are written by the code that acts."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: an edited trail proves nothing."""
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: the trail is append-only."""
        return False
