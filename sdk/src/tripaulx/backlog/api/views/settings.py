"""``settings/``: who is notified, who reports and the trusted domains.

Every route answers with the WHOLE settings screen, so the UI replaces its
state in one step. All of them are for workspace owners and admins.
"""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from tripaulx.accounts.api.permissions import IsWorkspaceAdmin
from tripaulx.backlog.models import BacklogSettings
from tripaulx.backlog.services import reauth, trusted_domains
from tripaulx.backlog.services.errors import DomainError, IdentityNotConfirmed

from ..serializers import (
    AddDomainSerializer,
    BacklogSettingsSerializer,
    PasskeyChallengeSerializer,
    SettingsResponseSerializer,
)
from .common import error, settings_response


class SettingsView(APIView):
    """Who receives the e-mail and who may send requests."""

    permission_classes = [IsWorkspaceAdmin]
    serializer_class = SettingsResponseSerializer

    def get(self, request: Request) -> Response:
        """Return the settings screen."""
        return settings_response(request)

    @extend_schema(
        request=BacklogSettingsSerializer, responses=SettingsResponseSerializer
    )
    def patch(self, request: Request) -> Response:
        """Save ``notified_users`` and/or ``reporters`` (never the domains)."""
        serializer = BacklogSettingsSerializer(
            BacklogSettings.load(), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return settings_response(request)


class ReauthPasskeyView(APIView):
    """A passkey challenge to confirm identity before trusting a domain."""

    permission_classes = [IsWorkspaceAdmin]
    serializer_class = PasskeyChallengeSerializer

    @extend_schema(request=None, responses=PasskeyChallengeSerializer)
    def post(self, request: Request) -> Response:
        """Return ``{ticket, options}`` for the passkeys of this account."""
        try:
            return Response(reauth.passkey_options(request.user, request))
        except IdentityNotConfirmed as exc:
            return error(str(exc))


class DomainsView(APIView):
    """Add a trusted domain, only with the password or a passkey."""

    permission_classes = [IsWorkspaceAdmin]
    serializer_class = SettingsResponseSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "backlog_reauth"

    @extend_schema(request=AddDomainSerializer, responses=SettingsResponseSerializer)
    def post(self, request: Request) -> Response:
        """Check the proof of identity, then add the normalized domain."""
        serializer = AddDomainSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            reauth.confirm(
                request.user,
                request=request,
                password=data.get("password", ""),
                ticket=data.get("ticket", ""),
                credential=data.get("credential"),
            )
            trusted_domains.add(data["domain"])
        except (IdentityNotConfirmed, DomainError) as exc:
            return error(str(exc))
        return settings_response(request)


class DomainView(APIView):
    """Remove a trusted domain and the outside addresses of that domain."""

    permission_classes = [IsWorkspaceAdmin]
    serializer_class = SettingsResponseSerializer

    @extend_schema(request=None, responses=SettingsResponseSerializer)
    def delete(self, request: Request, domain: str) -> Response:
        """Remove ``domain``; its e-mails stop receiving at once."""
        trusted_domains.remove(domain)
        return settings_response(request)
