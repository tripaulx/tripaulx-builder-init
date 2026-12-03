"""Decorators of the native refresh and logout.

The other native routes reuse the web documentation (see :mod:`.schema`).
"""

from __future__ import annotations

from drf_spectacular.utils import OpenApiResponse, extend_schema

from ..openapi import errors
from ..serializers.native import (
    NativeLogoutSerializer,
    NativeRefreshSerializer,
    NativeTokensResponse,
)

NATIVE_REFRESH = extend_schema(
    request=NativeRefreshSerializer,
    responses={
        200: NativeTokensResponse,
        **errors(
            {
                400: ("invalid",),
                401: ("session_revoked", "session_expired", "token_not_valid"),
                429: ("throttled",),
            }
        ),
    },
    auth=[],
    description=(
        "Rotates the session's refresh token. The previous token, inside the "
        "grace window, gets the current pair again; an older one, or one "
        "from another installation, revokes the session (`session_revoked`)."
    ),
)
NATIVE_LOGOUT = extend_schema(
    request=NativeLogoutSerializer,
    responses={
        204: OpenApiResponse(description="Signed out."),
        **errors({400: ("invalid",), 401: ("not_authenticated",)}),
    },
    auth=[{"jwtAuth": []}, {}],
    description=(
        "Ends the session of `refresh` and the bearer's, and stops trusting "
        "this installation for the second factor. The bearer is optional. "
        "`everywhere` needs a valid bearer or the current refresh token: an "
        "older generation is a reuse, which revokes its session instead."
    ),
)
