"""Admin of the partners app, on the public schema only.

The platform operator decides which workspace is a partner here. Clients and
seats are shown read-only: they are created and revoked by the partner itself,
through its API, so every change goes through the rules and the audit trail.
E-mails are encrypted: shown in clear, searched by the exact address.
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.core.admin_scope import PublicSchemaAdmin
from tripaulx.vault.pii.admin import PersonalDataAdminMixin

from ..models import Partner, PartnerClient, PartnerSeat


@admin.register(Partner)
class PartnerAdmin(PublicSchemaAdmin, admin.ModelAdmin):
    """Which workspaces may create and operate others."""

    list_display = ("workspace", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("workspace__name", "workspace__schema_name")
    autocomplete_fields = ("workspace",)
    readonly_fields = ("created_at",)


class _ReadOnlyAdmin(PersonalDataAdminMixin, PublicSchemaAdmin, admin.ModelAdmin):
    """Rows that only the partner's own flows may write."""

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        """Never: created by the partner through its API."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: changed by the partner through its API."""
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: a seat is revoked, not deleted, so its history stays."""
        return False


@admin.register(PartnerClient)
class PartnerClientAdmin(_ReadOnlyAdmin):
    """Which partner operates which workspace."""

    list_display = ("workspace", "partner", "created_by_email", "created_at")
    list_filter = ("partner",)
    search_fields = ("workspace__name", "workspace__schema_name")
    pii_search = {"created_by_email": "email"}
    exclude = ("created_by_email_index",)


@admin.register(PartnerSeat)
class PartnerSeatAdmin(_ReadOnlyAdmin):
    """Who of a partner holds an account in which client."""

    list_display = ("email", "client", "role", "created_at", "revoked_at")
    list_filter = ("client__partner", "role")
    pii_search = {"email": "email"}
    exclude = ("email_index",)
