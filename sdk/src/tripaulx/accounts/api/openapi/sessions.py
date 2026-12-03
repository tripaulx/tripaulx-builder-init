"""Decorators of the session endpoints: refresh, logout and the session list."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiResponse, extend_schema

from ..serializers import RefreshSerializer
from ..serializers.responses import TokenPairResponse
from ..serializers.sessions import (
    AuthSessionSerializer,
    LogoutSerializer,
    RevokedResponse,
)
from .errors import errors

NO_BEARER = {
    401: (
        "not_authenticated",
        "token_not_valid",
        "authentication_failed",
        "session_revoked",
    )
}
THROTTLED = {429: ("throttled",)}

REFRESH = extend_schema(
    request=RefreshSerializer,
    responses={
        200: TokenPairResponse,
        **errors(
            {
                400: ("invalid",),
                401: ("session_revoked", "session_expired", "token_not_valid"),
                **THROTTLED,
            }
        ),
    },
    description=(
        "Rotates the session's refresh token. The previous token, inside the "
        "grace window, gets the current pair again; an older one revokes the "
        "session (`session_revoked`)."
    ),
)
LOGOUT = extend_schema(
    request=LogoutSerializer,
    responses={204: OpenApiResponse(description="Signed out."), **errors(NO_BEARER)},
)
SESSION_LIST = extend_schema(
    responses={200: AuthSessionSerializer(many=True), **errors(NO_BEARER)}
)
SESSION_REVOKE = extend_schema(
    request=None,
    responses={
        204: OpenApiResponse(description="Session revoked."),
        **errors({**NO_BEARER, 404: ("not_found",), **THROTTLED}),
    },
)
SESSION_REVOKE_OTHERS = extend_schema(
    request=None,
    responses={200: RevokedResponse, **errors({**NO_BEARER, **THROTTLED})},
)
