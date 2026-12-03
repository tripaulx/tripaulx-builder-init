"""``items/``: send, list, read, handle and delete requests.

Admins see every request and handle them; a reporter sees only their own,
read-only. The screenshot is served decrypted through the application, never
through a bucket link.
"""

from __future__ import annotations

from itertools import chain
from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.http import StreamingHttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle

from tripaulx.accounts.api.permissions import IsWorkspaceAdmin
from tripaulx.backlog.conf import app_settings
from tripaulx.backlog.models import BacklogItem
from tripaulx.backlog.services import items, notifications, screenshots
from tripaulx.backlog.services.errors import ImageRejected, StorageUnavailable
from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.storage.exceptions import StorageError

from ..filters import FILTER_PARAMETERS, filter_items
from ..pagination import ItemPagination
from ..permissions import CanReport
from ..serializers import (
    BacklogItemSerializer,
    SubmitItemSerializer,
    UpdateItemSerializer,
)
from ..uploads import MemoryUpload, declared_too_large
from .common import UUID_URL, base_url, error


@extend_schema_view(list=extend_schema(parameters=FILTER_PARAMETERS))
class BacklogItemViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Requests of the workspace."""

    serializer_class = BacklogItemSerializer
    pagination_class = ItemPagination
    lookup_field = "id"
    lookup_value_regex = UUID_URL
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_permissions(self) -> list[BasePermission]:
        """Let reporters send and admins handle; everyone else only reads."""
        if self.action == "create":
            return [IsAuthenticated(), CanReport()]
        if self.action in ("partial_update", "destroy"):
            return [IsWorkspaceAdmin()]
        return [IsAuthenticated()]

    def get_throttles(self) -> list[BaseThrottle]:
        """Give sending its own, tighter bucket."""
        if self.action == "create":
            self.throttle_scope = "backlog_submit"
            return [ScopedRateThrottle()]
        return super().get_throttles()

    def get_queryset(self) -> QuerySet[BacklogItem]:
        """Return what the user may see; the list also takes the filters."""
        if getattr(self, "swagger_fake_view", False):
            return BacklogItem.objects.none()
        visible = items.visible_items(self.request.user)
        if self.action != "list":
            return visible
        return filter_items(visible, self.request.query_params)

    @extend_schema(
        request={"multipart/form-data": SubmitItemSerializer},
        responses={201: BacklogItemSerializer},
    )
    def create(self, request: Request) -> Response:
        """Register a request (multipart; ``screenshot`` is optional).

        400: invalid data or image. 503: the screenshot cannot be encrypted.
        """
        limit = app_settings.BACKLOG_SCREENSHOT_MAX_BYTES
        too_large = _("The screen crop exceeds the limit of %(limit)d MB.") % {
            "limit": limit // (1024 * 1024)
        }
        # BEFORE ``request.data`` is read: keep the file off the disk and
        # bound it.
        handler = MemoryUpload(request._request, limit=limit)
        request.upload_handlers = [handler]
        if declared_too_large(request._request, limit):
            return error(too_large)
        body = SubmitItemSerializer(data=request.data)
        if handler.overflowed:
            return error(too_large)
        body.is_valid(raise_exception=True)
        screenshot = request.data.get("screenshot")
        if isinstance(screenshot, str):
            screenshot = None
        try:
            item = items.create_item(
                request.user, screenshot=screenshot, **body.validated_data
            )
        except ImageRejected as exc:
            return error(str(exc))
        except StorageUnavailable as exc:
            return error(
                _("The screen crop could not be stored now. %(reason)s")
                % {"reason": exc},
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        origin = base_url(request)
        transaction.on_commit(lambda: notifications.notify_new(item, origin))
        return Response(
            BacklogItemSerializer(item).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=UpdateItemSerializer, responses=BacklogItemSerializer)
    def partial_update(self, request: Request, id: str | None = None) -> Response:
        """Change status and/or reply; closing notifies whoever sent it."""
        item = self.get_object()
        body = UpdateItemSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if items.update_item(item, **body.validated_data):
            origin = base_url(request)
            transaction.on_commit(lambda: notifications.notify_closed(item, origin))
        return Response(BacklogItemSerializer(item).data)

    @extend_schema(responses={(200, "image/*"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def screenshot(self, request: Request, id: str | None = None) -> Any:
        """Stream the decrypted screen crop. 404 when the request has none."""
        item = self.get_object()
        if not item.has_screenshot:
            return error(
                _("This request has no screen crop."), status.HTTP_404_NOT_FOUND
            )
        try:
            chunks = screenshots.read(item)
            first = next(chunks, b"")
        except StorageError:
            return error(
                _("The screen crop could not be read now."),
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        response = StreamingHttpResponse(
            chain([first], chunks), content_type=item.screenshot_content_type
        )
        if item.screenshot_size:
            response["Content-Length"] = str(item.screenshot_size)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response
