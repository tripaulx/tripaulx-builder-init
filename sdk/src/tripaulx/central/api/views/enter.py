"""Redeeming the pass inside the workspace: this is where its tokens are born."""

from __future__ import annotations

from typing import Any

from django.http import Http404
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.serializers import UserSerializer
from tripaulx.accounts.api.views.base import AccountsAPIView, login_response
from tripaulx.accounts.services import login, sessions, totp
from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.tenants.services import audit

from ...conf import app_settings
from ...models import EntryPass
from ...services import origins, passes, support
from ...services.errors import PassRefused
from .. import openapi
from ..serializers import EnterSerializer
from .base import on_public_schema

METHOD = "central"
#: Login method of a pass whose workspace was unlocked with a passkey.
METHOD_PASSKEY = "central_passkey"


def staff_session(request: Request, user: Any, entry: EntryPass) -> Response:
    """Open the support session: one access token, no refresh, all audited.

    The session ends with the token, and the workspace can revoke it like any
    other (``sessions/``, or by deactivating the support account).
    """
    session = sessions.open_session(user, request, "support", access_only=True)
    access = sessions.build_access(session, **{support.CLAIM_ACTOR: entry.actor_email})
    audit.record(
        "staff.entry",
        schema=entry.target_schema,
        actor_email=entry.actor_email,
        actor_schema="public",
        request=request,
    )
    return Response(
        {
            "access": str(access),
            "user": UserSerializer(user).data,
            "staff_actor": entry.actor_email,
            "expires_in": int(access.lifetime.total_seconds()),
        }
    )


class EnterView(AccountsAPIView):
    """Trade a valid pass for the tokens of THIS workspace.

    The e-mail code and the password were already checked by the central
    login. An account with an authenticator app is still asked for its code:
    the answer is then the usual ``mfa_required`` challenge and the login ends
    at ``login/verify/``. A workspace unlocked with a passkey is not asked
    again, as in the workspace's own passkey login: the passkey is the strong
    factor. A staff pass opens the support account with a single access token
    that cannot be renewed.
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

    @openapi.ENTER
    def post(self, request: Request) -> Response:
        """Redeem the pass."""
        raw = self.validated(EnterSerializer)["entry_pass"]
        try:
            if not origins.origin_allowed(request):
                raise PassRefused("origin")
            user, entry = passes.redeem(request, raw)
        except PassRefused as refused:
            passes.log_refusal(refused)
            raise
        if entry.kind == EntryPass.Kind.STAFF:
            return staff_session(request, user, entry)
        if entry.method == EntryPass.Method.PASSKEY:
            outcome = login.complete_login(user, request, METHOD_PASSKEY)
            return login_response(outcome)
        if totp.is_enabled(user):
            challenge = {"mfa_required": True, "mfa_method": "totp"}
            return Response({**challenge, "ticket": login.make_ticket(user)})
        return login_response(login.complete_login(user, request, METHOD))
