"""Admin of the audit trail: read-only, public schema only.

The actor's e-mail, the detail and the IP are encrypted at rest and shown in
clear here; the search box finds an actor by the exact address, through the
global blind index.
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.core.admin_scope import PublicSchemaAdmin
from tripaulx.vault.pii.admin import PersonalDataAdminMixin

from ..models import WorkspaceEvent


@admin.register(WorkspaceEvent)
class WorkspaceEventAdmin(PersonalDataAdminMixin, PublicSchemaAdmin, admin.ModelAdmin):
    """The trail can be read and searched; nothing in it can be changed."""

    pii_search = {"actor_email": "email"}
    list_display = (
        "created_at",
        "workspace_schema",
        "action",
        "actor_email",
        "actor_schema",
        "ip_address",
    )
    list_filter = ("action", "workspace_schema")
    search_fields = ("workspace_schema",)
    exclude = ("actor_email_index",)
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
