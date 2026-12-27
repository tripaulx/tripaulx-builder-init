"""The caller's own notifications: list, badge, mark as read.

Nothing here takes a user: a person only ever reaches their own list, and the
schema-bound token keeps it inside the workspace.
"""

from __future__ import annotations

from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.views.base import AccountsAPIView, AccountsListAPIView
from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.notifications.models import Notification
from tripaulx.notifications.services import inbox

from ..pagination import NotificationPagination
from ..serializers import (
    MarkReadSerializer,
    NotificationSerializer,
    UnreadSerializer,
    UpdatedSerializer,
)

TAGS = ["notifications"]


class NotificationListView(AccountsListAPIView):
    """The list, newest first (cursor pagination)."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    pagination_class = NotificationPagination
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "notifications"

    def get_queryset(self) -> QuerySet[Notification]:
        """Return the caller's notifications, optionally only the unread."""
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        only_unread = self.request.query_params.get("unread") in ("1", "true")
        return inbox.feed(self.request.user, unread=only_unread)

    @extend_schema(
        tags=TAGS,
        parameters=[
            OpenApiParameter("unread", OpenApiTypes.BOOL, description="Only unread.")
        ],
    )
    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        """List the caller's notifications."""
        return super().get(request, *args, **kwargs)


class UnreadView(AccountsAPIView):
    """The number on the bell (cheap: clients poll it)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "notifications"

    @extend_schema(responses=UnreadSerializer, tags=TAGS)
    def get(self, request: Request) -> Response:
        """Return how many notifications the caller has not read."""
        return Response({"count": inbox.unread_count(request.user)})


class ReadView(AccountsAPIView):
    """Mark some or all as read."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "notifications"

    @extend_schema(request=MarkReadSerializer, responses=UpdatedSerializer, tags=TAGS)
    def post(self, request: Request) -> Response:
        """Mark ``ids`` (or everything, without them) as read."""
        ids = self.validated(MarkReadSerializer).get("ids")
        return Response({"updated": inbox.mark_read(request.user, ids)})
