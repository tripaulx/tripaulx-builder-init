"""Invitations: admins create, list, resend and revoke; the invitee accepts."""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.tenants.services import routing
from tripaulx.tenants.services.domains import workspace_url

from ...services import invitations, login
from .. import openapi
from ..permissions import IsWorkspaceAdmin
from ..schema import untyped
from ..serializers import (
    InvitationAcceptSerializer,
    InvitationCreateSerializer,
    InvitationSerializer,
)
from .base import AccountsAPIView, AccountsListAPIView, login_response


def link_origin(request: Request) -> str:
    """Return the address of this workspace that the e-mailed link opens.

    By subdomain it is the host the admin is on (a custom domain included).
    Routed by path, the host alone is the public schema, where the token does
    not exist: the link needs the workspace's own URL (``/w/<id>``).
    """
    if routing.mode() == routing.SUBDOMAIN:
        return f"{request.scheme}://{request.get_host()}"
    return workspace_url(request, request.tenant)


class InvitationListView(AccountsListAPIView):
    """List pending invitations (GET) or invite someone (POST)."""

    permission_classes = [IsWorkspaceAdmin]
    serializer_class = InvitationSerializer

    def get_queryset(self) -> QuerySet:
        """Invitations not accepted nor revoked."""
        return invitations.pending().select_related("invited_by")

    def post(self, request: Request) -> Response:
        """Create the invitation and e-mail it (a link, or a notice: see the mode)."""
        data = self.validated(InvitationCreateSerializer)
        tenant = getattr(request, "tenant", None)
        invitation = invitations.create(
            request.user,
            data["email"],
            data["role"],
            origin=link_origin(request),
            workspace=getattr(tenant, "name", ""),
            full_name=data["full_name"],
        )
        return Response(
            InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED
        )


class InvitationDetailView(AccountsAPIView):
    """Revoke a pending invitation."""

    permission_classes = [IsWorkspaceAdmin]

    @untyped
    def delete(self, request: Request, pk: Any) -> Response:
        """Revoke it; the link stops working."""
        invitations.revoke(pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationResendView(AccountsAPIView):
    """E-mail a pending invitation again, with a new validity (POST)."""

    permission_classes = [IsWorkspaceAdmin]

    @extend_schema(request=None, responses=InvitationSerializer)
    def post(self, request: Request, pk: Any) -> Response:
        """Resend it and return it; in link mode the previous link stops working."""
        tenant = getattr(request, "tenant", None)
        invitation = invitations.resend(
            request.user,
            pk,
            origin=link_origin(request),
            workspace=getattr(tenant, "name", ""),
        )
        return Response(InvitationSerializer(invitation).data)


class InvitationAcceptView(AccountsAPIView):
    """Accept an invitation: create the account and log in."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_register"
    serializer_class = InvitationAcceptSerializer

    @openapi.INVITATION_ACCEPT
    def post(self, request: Request) -> Response:
        """Create the user (verified e-mail, invited role) and return tokens."""
        data = self.validated(InvitationAcceptSerializer)
        user = invitations.accept(
            data["token"],
            data["password"],
            data["password_confirm"],
            full_name=data["full_name"],
            first_name=data["first_name"],
            last_name=data["last_name"],
        )
        outcome = login.complete_login(user, request, "invitation")
        response = login_response(outcome)
        response.status_code = status.HTTP_201_CREATED
        return response
