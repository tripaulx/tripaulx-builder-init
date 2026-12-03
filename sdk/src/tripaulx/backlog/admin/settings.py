"""Admin of the backlog settings (singleton) and the outside addresses."""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.backlog.models import BacklogSettings, NoticeEmail
from tripaulx.core.admin_scope import WorkspaceSchemaAdmin
from tripaulx.vault.pii.admin import PersonalDataAdminMixin


@admin.register(BacklogSettings)
class BacklogSettingsAdmin(WorkspaceSchemaAdmin, admin.ModelAdmin):
    """The single settings row of the workspace.

    ``trusted_domains`` is read-only here too: adding one requires the
    password or a passkey, which only the API checks.
    """

    filter_horizontal = ("notified_users", "reporters")
    readonly_fields = ("trusted_domains", "updated_at")

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Allow adding only while the singleton does not exist yet."""
        return (
            super().has_add_permission(request) and not BacklogSettings.objects.exists()
        )

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Refuse deleting: the singleton always exists."""
        return False


@admin.register(NoticeEmail)
class NoticeEmailAdmin(PersonalDataAdminMixin, WorkspaceSchemaAdmin, admin.ModelAdmin):
    """Outside addresses: read and remove; adding needs the code flow."""

    list_display = ("email", "confirmed_at", "added_by", "created_at")
    pii_search = {"email": "email"}

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> list[str]:
        """Every field is read-only (the code is a hash and stays one)."""
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Refuse adding: an address only enters through the confirmation code."""
        return False
