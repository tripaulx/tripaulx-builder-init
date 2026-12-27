"""Delivery status of the notifications, to answer "did it go out?"."""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.core.admin_scope import WorkspaceSchemaAdmin
from tripaulx.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(WorkspaceSchemaAdmin, admin.ModelAdmin):
    """Kind and dates only: the text belongs to the person."""

    list_display = ("kind", "user", "created_at", "read_at", "emailed_at", "pushed_at")
    list_filter = ("kind",)
    list_select_related = ("user",)
    fields = (
        "id",
        "user",
        "kind",
        "tone",
        "key",
        "created_at",
        "read_at",
        "emailed_at",
        "pushed_at",
    )
    readonly_fields = fields

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Refuse adding: notifications come from ``notify``."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Read only."""
        return False
