"""Base of the partner views: the partner workspace, its owners and admins."""

from __future__ import annotations

from typing import Any

from django.http import Http404
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request

from tripaulx.accounts.api.permissions import IsWorkspaceAdmin
from tripaulx.accounts.api.views.base import AccountsAPIView
from tripaulx.tenants.services.domains import workspace_url

from ...models import Partner, PartnerClient, PartnerSeat
from ...services import scope, seats


class PartnerAPIView(AccountsAPIView):
    """An endpoint that only exists in the workspace of an active partner.

    Anywhere else it answers 404 before anything is checked, so an ordinary
    workspace does not even learn that the feature exists.
    """

    permission_classes = [IsAuthenticated, IsWorkspaceAdmin]
    partner: Partner

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """Resolve the partner from the schema of the request."""
        partner = scope.current_partner()
        if partner is None:
            raise Http404
        self.partner = partner
        super().initial(request, *args, **kwargs)


def client_payload(request: Request, client: PartnerClient) -> dict[str, Any]:
    """Describe a client workspace."""
    return {
        "id": str(client.workspace.public_id),
        "name": client.workspace.name,
        "url": workspace_url(request, client.workspace),
        "is_active": client.workspace.is_active,
        "created_at": client.created_at,
        "seats": seats.of_client(client).count(),
    }


def seat_payload(seat: PartnerSeat) -> dict[str, Any]:
    """Describe a seat."""
    return {
        "id": seat.pk,
        "email": seat.email,
        "member": seat.member_id,
        "role": seat.role,
        "granted_by": seat.granted_by_email,
        "created_at": seat.created_at,
    }
