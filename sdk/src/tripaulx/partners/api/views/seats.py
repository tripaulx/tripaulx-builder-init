"""Seats of the partner's members in one client workspace."""

from __future__ import annotations

from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.schema import untyped
from tripaulx.accounts.services import members
from tripaulx.accounts.services.errors import NotFound

from ...services import scope, seats
from ..serializers import SeatSerializer
from .base import PartnerAPIView, seat_payload


class SeatsView(PartnerAPIView):
    """List who of the partner has access to a client, or give access."""

    serializer_class = SeatSerializer

    @untyped
    def get(self, request: Request, workspace: str) -> Response:
        """Return the active seats of the client, by e-mail."""
        client = scope.client(self.partner, workspace)
        found = sorted(seats.of_client(client), key=lambda seat: seat.email.casefold())
        return Response({"seats": [seat_payload(seat) for seat in found]})

    def post(self, request: Request, workspace: str) -> Response:
        """Grant a seat to a member of the partner."""
        client = scope.client(self.partner, workspace)
        data = self.validated(SeatSerializer)
        seat = seats.grant(
            client,
            members.get_member(data["member"]),
            role=data["role"],
            actor=request.user,
            request=request,
        )
        return Response(seat_payload(seat), status=status.HTTP_201_CREATED)


class SeatView(PartnerAPIView):
    """Revoke one seat."""

    @untyped
    def delete(self, request: Request, workspace: str, seat: int) -> Response:
        """Deactivate the account behind the seat and end its sessions."""
        client = scope.client(self.partner, workspace)
        found = seats.of_client(client).filter(pk=seat).first()
        if found is None:
            raise NotFound(_("Seat not found."))
        seats.revoke(found, actor=request.user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
