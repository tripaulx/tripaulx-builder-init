"""Session endpoints: refresh, logout and the current user."""

from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from tripaulx.core.throttling import ScopedRateThrottle

from ...services import cookies, sessions
from .. import openapi
from ..serializers import UserSerializer
from ..serializers.sessions import LogoutSerializer, RefreshRequestSerializer
from .base import AccountsAPIView


class TokenRefreshView(AccountsAPIView):
    """Rotate the session's refresh token; reuse of an old one ends it.

    The route is anonymous (the refresh token *is* the credential) and has
    its own throttle bucket: in the shared ``anon`` bucket, many users behind
    one IP would exhaust it. With ``REFRESH_COOKIE`` on, the token comes from
    the cookie when the body has none, and the rotated one goes back into the
    cookie. See :mod:`tripaulx.accounts.services.sessions.refresh`.
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_refresh"
    serializer_class = RefreshRequestSerializer

    def get_authenticate_header(self, request: Request) -> str:
        """Keep a refused token a 401 (DRF turns it into 403 without one)."""
        return f'{jwt_settings.AUTH_HEADER_TYPES[0]} realm="api"'

    @openapi.REFRESH
    def post(self, request: Request) -> Response:
        """Answer the next ``access``/``refresh`` pair of the session."""
        body = request.data if hasattr(request.data, "get") else {}
        raw = body.get("refresh") or cookies.read_refresh(request)
        serializer = RefreshRequestSerializer(data={"refresh": raw})
        serializer.is_valid(raise_exception=True)
        return Response(sessions.refresh(serializer.validated_data["refresh"], request))


class LogoutView(AccountsAPIView):
    """End this session (or every one); leaving always "works"."""

    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    @openapi.LOGOUT
    def post(self, request: Request) -> Response:
        """Revoke the bearer's session and the given refresh token's family.

        ``{"everywhere": true}`` signs the user out of every device.
        """
        data = self.validated(LogoutSerializer)
        if data["everywhere"]:
            sessions.logout_everywhere(request.user)
        else:
            raw = data["refresh"] or cookies.read_refresh(request)
            sessions.logout(request.user, sessions.sid_of(request), raw)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        cookies.clear_refresh(request, response)
        return response


class MeView(AccountsAPIView):
    """The authenticated user."""

    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get(self, request: Request) -> Response:
        """Return the current user."""
        return Response(UserSerializer(request.user).data)
