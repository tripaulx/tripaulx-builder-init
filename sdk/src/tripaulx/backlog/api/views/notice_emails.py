"""``settings/emails/``: outside addresses and their 3-digit confirmation."""

from __future__ import annotations

import uuid

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from tripaulx.accounts.api.permissions import IsWorkspaceAdmin
from tripaulx.backlog.models import NoticeEmail
from tripaulx.backlog.services import notice_emails
from tripaulx.backlog.services.errors import NoticeEmailError

from ..serializers import (
    AddNoticeEmailSerializer,
    ConfirmCodeSerializer,
    SettingsResponseSerializer,
)
from .common import error, settings_response


class _AdminView(APIView):
    """Base of the routes below: admins only, the settings screen back."""

    permission_classes = [IsWorkspaceAdmin]
    serializer_class = SettingsResponseSerializer


class NoticeEmailsView(_AdminView):
    """Add an outside address (pending) and send it the code."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "backlog_email_code"

    @extend_schema(
        request=AddNoticeEmailSerializer, responses=SettingsResponseSerializer
    )
    def post(self, request: Request) -> Response:
        """Add the address; its domain must already be trusted."""
        serializer = AddNoticeEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            notice_emails.add(serializer.validated_data["email"], by=request.user)
        except NoticeEmailError as exc:
            return error(str(exc))
        return settings_response(request)


class NoticeEmailView(_AdminView):
    """Remove an outside address."""

    @extend_schema(request=None, responses=SettingsResponseSerializer)
    def delete(self, request: Request, pk: uuid.UUID) -> Response:
        """Delete the address (pending or confirmed)."""
        NoticeEmail.objects.filter(pk=pk).delete()
        return settings_response(request)


class NoticeEmailConfirmView(_AdminView):
    """Check the 3-digit code (the attempt limit lives in the service)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "backlog_email_confirm"

    @extend_schema(request=ConfirmCodeSerializer, responses=SettingsResponseSerializer)
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        """Confirm the address; a malformed code does not count an attempt."""
        serializer = ConfirmCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        get_object_or_404(NoticeEmail, pk=pk)
        try:
            notice_emails.confirm(pk, serializer.validated_data["code"])
        except NoticeEmailError as exc:
            return error(str(exc))
        return settings_response(request)


class NoticeEmailResendView(_AdminView):
    """Send a new code; the previous one stops working."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "backlog_email_code"

    @extend_schema(request=None, responses=SettingsResponseSerializer)
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        """Issue and e-mail another code (at most one per minute)."""
        item = get_object_or_404(NoticeEmail, pk=pk)
        try:
            notice_emails.resend(item, by=request.user)
        except NoticeEmailError as exc:
            return error(str(exc))
        return settings_response(request)
