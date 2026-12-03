"""Native views: the web flows behind :class:`~.base.NativeMixin`.

Most are the web view classes with the mixin first in the MRO (:func:`native`),
so the domain logic and its documentation are shared. Refresh and logout
have their own views: the token only comes in the body, and a logout must
work with an expired access token.
"""

from __future__ import annotations

from typing import Any

from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken

from tripaulx.core.throttling import ScopedRateThrottle

from ...services import sessions
from ..authentication import TenantJWTAuthentication
from ..serializers.native import NativeLogoutSerializer, NativeRefreshSerializer
from ..views.base import AccountsAPIView
from .base import NativeMixin
from .openapi import NATIVE_LOGOUT, NATIVE_REFRESH
from .schema import document


def native(
    view: type,
    responses: dict[int, Any] | None = None,
    tag: str = "native-auth",
    **schema: Any,
) -> type:
    """Return the native version of the web view class ``view``.

    ``responses`` replaces the documented success shapes (by status);
    ``schema`` sets other attributes of the native schema (see
    :class:`~.schema.NativeSchemaMixin`).
    """
    attrs = {"__module__": view.__module__, "__doc__": view.__doc__}
    found = type(f"Native{view.__name__}", (NativeMixin, view), attrs)
    document(found, tag, responses or {}, **schema)
    return found


def _bearer(request: Request) -> tuple[Any, str | None]:
    """Return the user and session of a valid bearer, or ``(None, None)``."""
    try:
        found = TenantJWTAuthentication().authenticate(request)
    except (AuthenticationFailed, InvalidToken):
        return None, None
    if found is None:
        return None, None
    user, token = found
    request.auth = token
    return user, sessions.sid_of(request)


class NativeTokenRefreshView(NativeMixin, AccountsAPIView):
    """Rotate a native session's refresh token; reuse of an old one ends it.

    The token comes in the body only. Inside the grace window the previous
    token gets the current pair again (a retried request); past it, the whole
    session is revoked and the app signs in again.
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "native_refresh"
    serializer_class = NativeRefreshSerializer

    @NATIVE_REFRESH
    def post(self, request: Request) -> Response:
        """Answer the next pair of the session."""
        raw = self.validated(NativeRefreshSerializer)["refresh"]
        return Response(sessions.refresh(raw, request))


class NativeLogoutView(NativeMixin, AccountsAPIView):
    """Sign the app out: the refresh token's session, or every session.

    The bearer is optional, so an app whose access token expired still signs
    out with its refresh token. ``{"everywhere": true}`` needs a valid bearer
    or the current refresh token of a live session (an older one is a reuse).
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "native_refresh"
    serializer_class = NativeLogoutSerializer

    @NATIVE_LOGOUT
    def post(self, request: Request) -> Response:
        """End the session(s); leaving always works otherwise."""
        data = self.validated(NativeLogoutSerializer)
        user, sid = _bearer(request)
        done = sessions.logout_native(
            sessions.client_of(request),
            data["refresh"],
            user=user,
            bearer_sid=sid,
            everywhere=data["everywhere"],
            request=request,
        )
        if not done:
            raise NotAuthenticated()
        return Response(status=status.HTTP_204_NO_CONTENT)


document(NativeTokenRefreshView, "native-auth", {})
document(NativeLogoutView, "native-auth", {})
