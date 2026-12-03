"""Read-only admin of sessions, with an action that revokes them.

The device name, IPs and user agent are encrypted personal data: shown in
clear, never searched (search by the user's exact e-mail instead). The
installation index and the legacy token id are hidden. Deleting a row
revokes it first, so its cached state and its access tokens end with it.
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from ..models import AuthSession
from ..services import sessions
from .security import ReadOnlyAdmin


@admin.register(AuthSession)
class AuthSessionAdmin(ReadOnlyAdmin):
    """Sessions: who is signed in where; revoking one signs that device out."""

    list_display = (
        "user",
        "client_kind",
        "method",
        "last_seen_at",
        "expires_at",
        "revoked_at",
        "revoked_reason",
    )
    list_filter = ("client_kind", "revoked_reason")
    search_fields = ("user__email",)
    exclude = ("installation", "legacy_jti")
    actions = ("revoke_sessions",)

    @admin.action(description=gettext_lazy("Revoke the selected sessions"))
    def revoke_sessions(
        self, request: HttpRequest, queryset: QuerySet[AuthSession]
    ) -> None:
        """Revoke the selected sessions (their access tokens stop at once)."""
        count = sessions.revoke(queryset, "admin")
        self.message_user(
            request,
            _("%(count)d session(s) revoked.") % {"count": count},
            messages.SUCCESS,
        )

    def delete_model(self, request: HttpRequest, obj: Any) -> None:
        """Revoke the session, then delete it."""
        sessions.revoke(AuthSession.objects.filter(pk=obj.pk), "admin")
        super().delete_model(request, obj)

    def delete_queryset(
        self, request: HttpRequest, queryset: QuerySet[AuthSession]
    ) -> None:
        """Revoke the selected sessions, then delete them."""
        sessions.revoke(queryset, "admin")
        super().delete_queryset(request, queryset)
