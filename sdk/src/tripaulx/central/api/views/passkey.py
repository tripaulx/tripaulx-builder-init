"""Step 4 with a passkey: unlock a workspace without its password."""

from __future__ import annotations

import json

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.conf import app_settings as accounts_settings

from ...services import flow, sessions
from ..serializers import PasskeyUnlockSerializer, WorkspaceSerializer
from .base import CentralAPIView


class PasskeyOptionsView(CentralAPIView):
    """Options of the passkey ceremony for one workspace of the session.

    The client passes ``options`` to ``navigator.credentials.get`` and posts
    the result to ``passkey/verify/`` within ``expires_in`` seconds. A
    workspace that cannot be unlocked with a passkey from this page answers
    400 with ``passkey_unavailable``.
    """

    throttle_scope = "central_passkey"
    serializer_class = WorkspaceSerializer

    @extend_schema(request=WorkspaceSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        """Return the options; the challenge stays on the server."""
        session = sessions.require(request)
        data = self.validated(WorkspaceSerializer)
        found = flow.passkey_options(request, session, data["workspace"])
        ttl = int(accounts_settings.WEBAUTHN_CHALLENGE_TTL)
        return Response({"options": found, "expires_in": ttl})


class PasskeyVerifyView(CentralAPIView):
    """Unlock one workspace with a passkey of the account in it.

    A failed assertion counts toward the same lockout as a wrong password.
    """

    throttle_scope = "central_passkey"
    serializer_class = PasskeyUnlockSerializer

    @extend_schema(request=PasskeyUnlockSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        """Check the assertion; answer with the updated list."""
        session = sessions.require(request)
        data = self.validated(PasskeyUnlockSerializer)
        credential = json.dumps(data["credential"])
        flow.unlock_with_passkey(request, session, data["workspace"], credential)
        return Response({"workspaces": flow.workspaces(request, session)})
