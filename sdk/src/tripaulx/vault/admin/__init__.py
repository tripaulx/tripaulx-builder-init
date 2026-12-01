"""Admin of the vault: versions only, on the public schema, never the bytes."""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.core.admin_scope import PublicSchemaAdmin

from ..models import WorkspaceKey


@admin.register(WorkspaceKey)
class WorkspaceKeyAdmin(PublicSchemaAdmin, admin.ModelAdmin):
    """Which version each workspace uses; nothing can be changed by hand."""

    list_display = ("workspace_schema", "version", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("workspace_schema",)
    fields = ("workspace_schema", "version", "is_active", "created_at")

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        """Never: keys are created by the vault itself."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: use ``rotate_workspace_key``."""
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: deleting a key destroys every value it encrypted."""
        return False
