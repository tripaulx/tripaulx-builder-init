"""Steps 3 to 5 and sign-out, all behind the central session."""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from ...services import flow, pass_binding, sessions
from .. import openapi
from ..serializers import PasswordSerializer, WorkspaceSerializer
from .base import CentralAPIView


class WorkspacesView(CentralAPIView):
    """List the workspaces where the session's e-mail is proven."""

    throttle_scope = "central_read"

    @openapi.WORKSPACES
    def get(self, request: Request) -> Response:
        """Return the list, checked again on every call."""
        session = sessions.require(request)
        return Response({"workspaces": flow.workspaces(request, session)})


class PasswordView(CentralAPIView):
    """Unlock one workspace with the password of the account in it."""

    throttle_scope = "central_password"
    serializer_class = PasswordSerializer

    @openapi.PASSWORD
    def post(self, request: Request) -> Response:
        """Check the password; answer with the updated list."""
        session = sessions.require(request)
        data = self.validated(PasswordSerializer)
        flow.unlock_workspace(session, data["workspace"], data["password"])
        return Response({"workspaces": flow.workspaces(request, session)})


class EntryPassView(CentralAPIView):
    """Mint the single-use pass of an unlocked workspace.

    The client posts ``entry_pass`` to ``enter_url`` within ``expires_in``
    seconds. A workspace that is not unlocked answers 403 with
    ``password_required``. In cookie mode the answer also sets the cookie the
    pass is bound to (see ``services.pass_binding``).
    """

    throttle_scope = "central_enter"
    serializer_class = WorkspaceSerializer

    @openapi.ENTRY_PASS
    def post(self, request: Request) -> Response:
        """Issue the pass."""
        session = sessions.require(request)
        data = self.validated(WorkspaceSerializer)
        response = Response(flow.enter(request, session, data["workspace"]))
        pass_binding.attach(request, response)
        return response


class ForgetView(CentralAPIView):
    """Sign out of the central login: nothing stays unlocked in this client."""

    throttle_scope = "central_read"

    @openapi.FORGET
    def post(self, request: Request) -> Response:
        """End the session."""
        sessions.forget(sessions.require(request))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        sessions.detach(response, request)
        return response
