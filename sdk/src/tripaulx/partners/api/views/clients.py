"""The client workspaces of the partner."""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.schema import untyped

from ...services import clients, scope
from ..serializers import ClientSerializer
from .base import PartnerAPIView, client_payload


class ClientsView(PartnerAPIView):
    """List the clients of this partner, or create one.

    Creating takes a few seconds: the schema of the new workspace is built in
    the same request. Whoever creates it gets the first seat, as owner.
    """

    serializer_class = ClientSerializer

    @untyped
    def get(self, request: Request) -> Response:
        """Return the clients, by name."""
        found = scope.clients(self.partner).order_by("workspace__name")
        return Response({"workspaces": [client_payload(request, c) for c in found]})

    def post(self, request: Request) -> Response:
        """Create a client workspace."""
        data = self.validated(ClientSerializer)
        client = clients.create(
            self.partner, request.user, data["name"], slug=data["slug"], request=request
        )
        return Response(client_payload(request, client), status=status.HTTP_201_CREATED)
