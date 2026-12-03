"""Admin of the central login: read-only, on the public schema only.

These tables hold rows of every workspace, so they must never show up in the
admin of a workspace. Nothing here can be created or edited by hand; deleting
a row is how an operator revokes a session, a trusted browser or a proof.

The e-mails are kept as global blind indexes only: the search box takes an
exact address and finds its rows through the index. IPs and user agents are
encrypted and shown in clear to the operator.
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from tripaulx.core.admin_scope import PublicSchemaAdmin
from tripaulx.vault.pii.admin import PersonalDataAdminMixin

from ..models import CentralDevice, CentralSession, EmailProof, EntryPass


class _ReadOnlyAdmin(PersonalDataAdminMixin, PublicSchemaAdmin, admin.ModelAdmin):
    """Rows can be seen and deleted, never added or changed."""

    pii_index_search = {"email_index": ("email", "platform")}

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        """Never: every row is written by the login itself."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Never: a changed row would be a forged proof or session."""
        return False


@admin.register(EmailProof)
class EmailProofAdmin(_ReadOnlyAdmin):
    """Which account proved which e-mail, and how."""

    list_display = ("workspace_schema", "user_id", "via", "verified_at")
    list_filter = ("workspace_schema", "via")
    exclude = ("email",)


@admin.register(CentralSession)
class CentralSessionAdmin(_ReadOnlyAdmin):
    """Open central sessions; the token hash is not shown."""

    list_display = ("pk", "created_at", "expires_at", "issued_ip")
    exclude = ("token_hash", "email")


@admin.register(CentralDevice)
class CentralDeviceAdmin(_ReadOnlyAdmin):
    """Trusted browsers; the token hash is not shown."""

    list_display = ("pk", "created_at", "expires_at", "last_used_at", "issued_ip")
    exclude = ("token_hash", "email")


@admin.register(EntryPass)
class EntryPassAdmin(_ReadOnlyAdmin):
    """Passes issued in the last day; the token hash is not shown."""

    pii_search = {"actor_email": "email"}
    list_display = (
        "target_schema",
        "kind",
        "method",
        "actor_email",
        "created_at",
        "consumed_at",
    )
    list_filter = ("target_schema", "kind", "method")
    exclude = ("token_hash", "email")
