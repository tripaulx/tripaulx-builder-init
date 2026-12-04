"""Shared helpers of the session tests."""

from __future__ import annotations

from typing import Any

from rest_framework_simplejwt.tokens import AccessToken

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services.sessions.decode import PresentedToken
from tripaulx.accounts.services.tokens import tokens_for

from .helpers import ME, REFRESH, AccountsTestCase

LOGOUT = "/api/auth/logout/"
SESSIONS = "/api/auth/sessions/"
REVOKE_OTHERS = "/api/auth/sessions/revoke-others/"
BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
NO_GRACE = {**BASE, "SESSION_REUSE_GRACE_SECONDS": {"web": 0}}
LEGACY_ON = {**BASE, "SESSION_LEGACY_TOKENS": True}
LEGACY_NO_GRACE = {**NO_GRACE, "SESSION_LEGACY_TOKENS": True}


def claims(raw: str) -> dict[str, Any]:
    """Return the payload of a refresh token (verified)."""
    return dict(PresentedToken(raw).payload)


def access_claims(raw: str) -> dict[str, Any]:
    """Return the payload of an access token (verified)."""
    return dict(AccessToken(raw).payload)


def session_of(raw: str) -> AuthSession:
    """Return the session a token belongs to."""
    return AuthSession.objects.get(pk=claims(raw)["sid"])


class SessionTestCase(AccountsTestCase):
    """Accounts test case with a signed-in user and session helpers."""

    def setUp(self) -> None:
        """Create a verified user with one open session (``self.pair``)."""
        super().setUp()
        self.user = self.verified_user()
        self.pair = tokens_for(self.user)

    def bearer(self, access: str) -> Any:
        """Return an anonymous client carrying ``access``."""
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return client

    def refresh(self, raw: str) -> Any:
        """POST ``raw`` to the refresh endpoint."""
        return self.anon_api_client().post(REFRESH, {"refresh": raw}, format="json")

    def me(self, access: str) -> Any:
        """GET the current user with ``access``."""
        return self.bearer(access).get(ME)
