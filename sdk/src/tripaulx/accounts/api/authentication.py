"""DRF authentication: SimpleJWT plus the workspace and the session checks.

Use it instead of the plain ``JWTAuthentication`` in
``DEFAULT_AUTHENTICATION_CLASSES`` (``tripaulx.settings.rest`` does). Why the
schema: see :mod:`tripaulx.accounts.services.tokens`. Why the session: an
access token of a revoked session (logout, "sign out this device", password
change, reuse of a refresh token) must stop working at once, not when it
expires.
"""

from __future__ import annotations

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import Token

from ..services import sessions
from ..services.sessions.decode import ENDED
from ..services.tokens import CLAIM_SID, check_schema


def check_session(token: Token) -> None:
    """Refuse an access token whose session is no longer active.

    A token without a session (issued before sessions existed) passes while
    ``SESSION_LEGACY_TOKENS`` is on; its absence never counts afterwards.
    """
    sid = token.get(CLAIM_SID)
    if sid is None:
        if sessions.legacy_accepted():
            return
    elif sessions.is_active(sid):
        return
    raise AuthenticationFailed(str(ENDED), code="session_revoked")


class TenantJWTAuthentication(JWTAuthentication):
    """Accept only tokens of live sessions issued in the current schema.

    The checks run in ``get_validated_token`` (not ``get_user``) so a foreign
    or revoked token dies before any user query hits this schema.
    """

    def get_validated_token(self, raw_token: bytes) -> Token:
        """Validate the signature, then the schema claim, then the session."""
        token = super().get_validated_token(raw_token)
        check_schema(token)
        check_session(token)
        return token
