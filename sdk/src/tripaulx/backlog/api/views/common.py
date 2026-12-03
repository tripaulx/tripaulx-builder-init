"""Pieces shared by the backlog views."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.backlog.models import BacklogSettings, NoticeEmail
from tripaulx.backlog.services import reauth

from ..serializers import (
    BacklogSettingsSerializer,
    NoticeEmailSerializer,
    UserSummarySerializer,
)

#: UUID in URLs.
UUID_URL = "[0-9a-fA-F-]{36}"


def error(message: str, code: int = status.HTTP_400_BAD_REQUEST) -> Response:
    """Answer a broken rule as ``{"detail": message}``."""
    return Response({"detail": message}, status=code)


def base_url(request: Request) -> str:
    """Origin of the request, so each workspace links to its own host."""
    return request.build_absolute_uri("/")


def settings_response(request: Request) -> Response:
    """Return the whole settings screen, as every ``settings/`` route does."""
    users = sorted(
        get_user_model().objects.filter(is_active=True),
        key=lambda user: (
            user.first_name.casefold(),
            user.last_name.casefold(),
            user.email.casefold(),
        ),
    )
    data = dict(BacklogSettingsSerializer(BacklogSettings.load()).data)
    data["users"] = UserSummarySerializer(users, many=True).data
    data["notice_emails"] = NoticeEmailSerializer(
        NoticeEmail.objects.all(), many=True
    ).data
    data["reauth"] = reauth.methods(request.user)
    return Response(data)
