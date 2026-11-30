"""Steps 3 to 5 and sign-out, all behind the central session."""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.schema import untyped

from ...services import flow, sessions
from ..serializers import PasswordSerializer, WorkspaceSerializer
from .base import CentralAPIView


class WorkspacesView(CentralAPIView):
    """List the workspaces where the session's e-mail is proven."""

    throttle_scope = "central_read"

    @untyped
    def get(self, request: Request) -> Response:
        """Return the list, checked again on every call."""
        session = sessions.require(request)
        return Response({"workspaces": flow.workspaces(request, session)})


class PasswordView(CentralAPIView):
    """Unlock one workspace with the password of the account in it."""

    throttle_scope = "central_password"
    serializer_class = PasswordSerializer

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
    ``password_required``.
    """

    throttle_scope = "central_enter"
    serializer_class = WorkspaceSerializer

    def post(self, request: Request) -> Response:
        """Issue the pass."""
        session = sessions.require(request)
        data = self.validated(WorkspaceSerializer)
        return Response(flow.enter(request, session, data["workspace"]))


class ForgetView(CentralAPIView):
    """Sign out of the central login: nothing stays unlocked in this client."""

    throttle_scope = "central_read"

    @untyped
    def post(self, request: Request) -> Response:
        """End the session."""
        sessions.forget(sessions.require(request))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        sessions.detach(response)
        return response
