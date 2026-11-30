"""Redeeming the pass inside the workspace: this is where its tokens are born."""

from __future__ import annotations

from django.http import Http404
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from tripaulx.accounts.api.views.base import AccountsAPIView, login_response
from tripaulx.accounts.services import login, totp

from ...conf import app_settings
from ...services import origins, passes
from ...services.errors import PassRefused
from ..serializers import EnterSerializer
from .base import on_public_schema

METHOD = "central"


class EnterView(AccountsAPIView):
    """Trade a valid pass for the tokens of THIS workspace.

    The e-mail code and the password were already checked by the central
    login. An account with an authenticator app is still asked for its code:
    the answer is then the usual ``mfa_required`` challenge and the login ends
    at ``login/verify/``.
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "central_enter"
    serializer_class = EnterSerializer

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """Answer 404 when the central login is off or this is not a workspace."""
        if not app_settings.CENTRAL_LOGIN_ENABLED or on_public_schema():
            raise Http404
        super().initial(request, *args, **kwargs)

    def post(self, request: Request) -> Response:
        """Redeem the pass."""
        raw = self.validated(EnterSerializer)["entry_pass"]
        try:
            if not origins.origin_allowed(request):
                raise PassRefused("origin")
            user = passes.redeem(request, raw)
        except PassRefused as refused:
            passes.log_refusal(refused)
            raise
        if totp.is_enabled(user):
            challenge = {"mfa_required": True, "mfa_method": "totp"}
            return Response({**challenge, "ticket": login.make_ticket(user)})
        return login_response(login.complete_login(user, request, METHOD))
