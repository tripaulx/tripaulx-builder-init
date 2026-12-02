"""Platform staff create and manage partner workspaces (public schema only).

The gate is the one of the staff entry (:class:`PlatformStaffAPIView`): an
active ``is_staff`` user of the public schema, with its JWT. A workspace token
is refused (401), anyone else who is signed in gets 403, and on a workspace
schema every route answers 404.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.schema import untyped
from tripaulx.central.api.views.staff import PlatformStaffAPIView
from tripaulx.tenants.services.domains import workspace_url

from ...models import Partner
from ...services import owners, platform
from ..serializers import PartnerCreateSerializer, PartnerUpdateSerializer


class PartnersAPIView(PlatformStaffAPIView):
    """Platform staff only, with the throttle of the platform endpoints."""

    throttle_scope = "platform_staff"


def partner_payload(request: Request, partner: Partner) -> dict[str, Any]:
    """Describe a partner, with its owners as the partner's schema knows them."""
    workspace = partner.workspace
    count = getattr(partner, "client_count", None)
    return {
        "id": str(workspace.public_id),
        "name": workspace.name,
        "url": workspace_url(request, workspace),
        "active": partner.is_active,
        "created_at": partner.created_at,
        "clients": partner.clients.count() if count is None else count,
        "owners": owners.owners(workspace),
    }


class PartnersView(PartnersAPIView):
    """List the partners, or create one and invite its owner.

    Creating takes a few seconds: the schema of the new workspace is built in
    the same request. The owner gets an e-mail with the invitation link.
    """

    @untyped
    def get(self, request: Request) -> Response:
        """Return the partners, by name."""
        found = platform.list_partners()
        return Response({"partners": [partner_payload(request, p) for p in found]})

    @extend_schema(
        request=PartnerCreateSerializer, responses={201: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request) -> Response:
        """Create the workspace, mark it partner and invite the owner."""
        data = self.validated(PartnerCreateSerializer)
        partner = platform.create_partner(
            name=data["name"],
            slug=data["slug"],
            owner_email=data["owner_email"],
            owner_name=data["owner_name"],
            actor=request.user,
            request=request,
        )
        body = {**partner_payload(request, partner), "owner_invited": True}
        return Response(body, status=status.HTTP_201_CREATED)


class PartnerView(PartnersAPIView):
    """Switch one partner on or off."""

    @extend_schema(
        request=PartnerUpdateSerializer, responses={200: OpenApiTypes.OBJECT}
    )
    def patch(self, request: Request, workspace: str) -> Response:
        """Set ``active``; off hides the partner endpoints in its workspace."""
        partner = platform.find_partner(workspace)
        active = self.validated(PartnerUpdateSerializer)["active"]
        platform.set_partner_active(
            partner, active, actor=request.user, request=request
        )
        return Response(partner_payload(request, partner))


class ResendInvitationView(PartnersAPIView):
    """Send the owner's invitation again (a new link; the old one stops)."""

    @untyped
    def post(self, request: Request, workspace: str) -> Response:
        """Refused once the owner joined (``owner_joined``)."""
        partner = platform.find_partner(workspace)
        invitation = platform.resend_owner_invitation(
            partner, actor=request.user, request=request
        )
        return Response(
            {
                "email": invitation.email,
                "expires_at": invitation.expires_at,
                "owner_invited": True,
            }
        )
