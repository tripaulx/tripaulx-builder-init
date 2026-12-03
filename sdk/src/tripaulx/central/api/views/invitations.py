"""Accept an informative invitation, behind the central session."""

from __future__ import annotations

from django.http import Http404
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.services import invitations

from ...services import flow, invitation_accept, sessions
from .. import openapi
from ..serializers import CentralInvitationAcceptSerializer
from .base import CentralAPIView


class InvitationAcceptView(CentralAPIView):
    """Create the account of an invitation entry; answer the updated list.

    Only in informative mode (``INVITATION_MODE``): in link mode it is a 404.
    The workspace comes back unlocked, so ``enter/`` issues its pass.
    """

    throttle_scope = "central_password"
    serializer_class = CentralInvitationAcceptSerializer

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """Answer 404 unless invitations are informative."""
        super().initial(request, *args, **kwargs)
        if not invitations.informative():
            raise Http404

    @openapi.INVITATION_ACCEPT
    def post(self, request: Request) -> Response:
        """Accept; the body may carry the fields of ``INVITATION_FIELDS``."""
        session = sessions.require(request)
        data = self.validated(CentralInvitationAcceptSerializer)
        names = invitations.field_names()
        invitation_accept.accept(
            session,
            data["workspace"],
            password=data["password"],
            confirmation=data["password_confirm"],
            full_name=data["full_name"],
            extra={name: request.data.get(name) for name in (*names[0], *names[1])},
        )
        return Response({"workspaces": flow.workspaces(request, session)})
