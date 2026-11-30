"""Steps 1 and 2: the e-mail and the code that proves it."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from ...services import flow, sessions
from ..serializers import CodeSerializer, StartSerializer
from .base import CentralAPIView


class StartView(CentralAPIView):
    """Ask for a code. Every valid address gets the same answer.

    The answer never tells whether the address has a workspace: it always
    carries a ``ticket`` for the next step.
    """

    throttle_scope = "central_start"
    serializer_class = StartSerializer

    def post(self, request: Request) -> Response:
        """Open the challenge."""
        started = flow.start(request, self.validated(StartSerializer)["email"])
        return Response(
            {
                "ticket": started.ticket,
                "expires_in": started.expires_in,
                "resend_in": started.resend_in,
            }
        )


class CodeView(CentralAPIView):
    """Check the code. Answers with the central session and its workspaces.

    ``session`` goes back in the ``X-Central-Session`` header of the next
    steps. It opens no workspace by itself.
    """

    throttle_scope = "central_code"
    serializer_class = CodeSerializer

    def post(self, request: Request) -> Response:
        """Prove the e-mail."""
        data = self.validated(CodeSerializer)
        session, token = flow.prove(request, data["ticket"], data["code"])
        return Response(
            {
                "session": token,
                "expires_in": sessions.seconds_left(session),
                "workspaces": flow.workspaces(request, session),
            }
        )
