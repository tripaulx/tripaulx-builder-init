"""What reaches the caller outside the application, kind by kind."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.views.base import AccountsAPIView
from tripaulx.notifications.services import preferences

from ..serializers import PreferenceChoiceSerializer, PreferencesSerializer
from .inbox import TAGS


class PreferencesView(AccountsAPIView):
    """Read the preferences and change one choice at a time."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=PreferencesSerializer, tags=TAGS)
    def get(self, request: Request) -> Response:
        """Return every kind with the state of its channels."""
        return Response(preferences.overview(request.user))

    @extend_schema(
        request=PreferenceChoiceSerializer, responses=PreferencesSerializer, tags=TAGS
    )
    def patch(self, request: Request) -> Response:
        """Turn one channel of one kind on or off; answer like ``GET``."""
        choice = self.validated(PreferenceChoiceSerializer)
        preferences.choose(
            request.user, choice["kind"], choice["channel"], choice["enabled"]
        )
        return Response(preferences.overview(request.user))
