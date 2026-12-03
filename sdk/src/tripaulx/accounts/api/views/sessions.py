"""Where the user is signed in: list sessions, end one, end the others."""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.core.throttling import ScopedRateThrottle

from ...models import AuthSession
from ...services import cookies, sessions
from ...services.errors import NotFound
from .. import openapi
from ..serializers.sessions import AuthSessionSerializer
from .base import AccountsAPIView, AccountsListAPIView


class SessionListView(AccountsListAPIView):
    """The user's live sessions, most recent activity first."""

    permission_classes = [IsAuthenticated]
    serializer_class = AuthSessionSerializer

    def get_queryset(self) -> QuerySet[AuthSession]:
        """Only the caller's own live sessions."""
        return sessions.listed(self.request.user).order_by("-last_seen_at")

    def get_serializer_context(self) -> dict[str, Any]:
        """Tell the serializer which session is the caller's."""
        return {**super().get_serializer_context(), "current": self.current()}

    def current(self) -> str | None:
        """Return the session id of the request."""
        return sessions.sid_of(self.request)

    @openapi.SESSION_LIST
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """List the sessions (paginated)."""
        return super().get(request, *args, **kwargs)


class SessionDetailView(AccountsAPIView):
    """Sign out one device; ending the current session is a logout."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_sessions"

    @openapi.SESSION_REVOKE
    def delete(self, request: Request, pk: Any) -> Response:
        """Revoke session ``pk`` of the caller; 404 for anyone else's."""
        if not sessions.revoke_one(request.user, pk):
            raise NotFound(_("Session not found."))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        if str(pk) == sessions.sid_of(request):
            cookies.clear_refresh(request, response)
        return response


class SessionRevokeOthersView(AccountsAPIView):
    """Sign out every device but this one."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_sessions"

    @openapi.SESSION_REVOKE_OTHERS
    def post(self, request: Request) -> Response:
        """Revoke the other sessions; answer how many, and what is left.

        ``legacy_remaining``: the caller's token is from before sessions, so
        the old refresh tokens were left alone; refresh, then ask again.
        """
        current = sessions.sid_of(request)
        count = sessions.revoke_others(request.user, current)
        remaining = sessions.legacy_remaining(request.user, current)
        return Response({"revoked": count, "legacy_remaining": remaining})
