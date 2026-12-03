"""Admin of the requests (for lookup; handling happens on the backlog page)."""

from __future__ import annotations

from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from tripaulx.backlog.models import BacklogItem
from tripaulx.core.admin_scope import WorkspaceSchemaAdmin


@admin.register(BacklogItem)
class BacklogItemAdmin(WorkspaceSchemaAdmin, admin.ModelAdmin):
    """Requests, soft-deleted ones included; never created here."""

    list_display = (
        "number",
        "kind",
        "status",
        "created_by_label",
        "page_url",
        "created_at",
        "deleted_at",
    )
    list_filter = ("kind", "status")
    # The text fields are encrypted: a request is found by its number.
    search_fields = ("=number",)
    readonly_fields = (
        "id",
        "number",
        "created_by",
        "created_by_label",
        "page_url",
        "page_title",
        "context",
        "screenshot_key",
        "screenshot_content_type",
        "screenshot_width",
        "screenshot_height",
        "screenshot_size",
        "created_at",
        "updated_at",
        "deleted_at",
    )

    def get_queryset(self, request: HttpRequest) -> QuerySet[BacklogItem]:
        """Show every row: the admin is where a deleted request is found."""
        return BacklogItem.all_objects.all()

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Refuse adding: requests come from the screens of the application."""
        return False
