"""Session endpoints: refresh, logout and the current user."""

from __future__ import annotations

from typing import Any

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenRefreshView as BaseRefreshView

from tripaulx.core.throttling import ScopedRateThrottle

from ...services import cookies
from ...services.tokens import TenantRefreshToken
from ..serializers import RefreshSerializer, UserSerializer
from .base import AccountsAPIView, AccountsErrorMixin


class TenantTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh bound to the workspace that issued the token.

    The route is anonymous (the refresh token *is* the credential), so it
    never passes through ``TenantJWTAuthentication``: without this token
    class, a refresh token from another workspace would buy a valid access
    token here.
    """

    token_class = TenantRefreshToken


class TokenRefreshView(AccountsErrorMixin, BaseRefreshView):
    """Refresh the access token, with its own throttle bucket.

    In the shared ``anon`` bucket, many users behind one IP would exhaust it
    and the refresh would start failing for people simply working. With
    ``REFRESH_COOKIE`` on, the token comes from the cookie when the body has
    none, and the rotated one goes back into the cookie.
    """

    serializer_class = TenantTokenRefreshSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_refresh"

    def get_serializer(self, *args: Any, **kwargs: Any) -> Any:
        """Feed the serializer from the cookie when the body brings no token."""
        data = kwargs.get("data")
        if data is not None and not data.get("refresh"):
            kwargs["data"] = {"refresh": cookies.read_refresh(self.request)}
        return super().get_serializer(*args, **kwargs)


class LogoutView(AccountsAPIView):
    """Blacklist the refresh token; leaving always "works"."""

    permission_classes = [IsAuthenticated]
    serializer_class = RefreshSerializer

    def post(self, request: Request) -> Response:
        """Blacklist the given refresh token, ignoring bad ones."""
        token = self.validated(RefreshSerializer)["refresh"]
        token = token or cookies.read_refresh(request)
        if token:
            try:
                TenantRefreshToken(token).blacklist()
            except (TokenError, InvalidToken):
                pass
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
