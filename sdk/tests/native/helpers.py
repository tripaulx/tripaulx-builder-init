"""Shared helpers of the native API tests."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from tests.accounts.helpers import PASSWORD, AccountsTestCase, code_from_mail

INSTALL = "6f1c2a7e-3b4d-4c5e-9f60-718293a4b5c6"
OTHER_INSTALL = "0b9d8e7f-6a5b-4c3d-8e1f-2a3b4c5d6e7f"
DEVICE = "Jane’s iPhone"

BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
ON = {**BASE, "NATIVE_API_ENABLED": True}
#: Every cookie mode on: native routes must still never use a cookie.
COOKIES = {**ON, "REFRESH_COOKIE": True, "CENTRAL_SESSION_COOKIE": True}

N = "/api/native/v1/auth/"
LOGIN = f"{N}login/"
VERIFY = f"{N}login/verify/"
REFRESH = f"{N}token/refresh/"
LOGOUT = f"{N}logout/"
SESSIONS = f"{N}sessions/"
PASSWORD_CHANGE = f"{N}password/change/"
ENTER = f"{N}enter/"
ME = "/api/auth/me/"
WEB_REFRESH = "/api/auth/token/refresh/"


def app_headers(installation: str = INSTALL, **extra: str) -> dict[str, str]:
    """Return the headers an iOS app sends (as test client keywords)."""
    return {
        "HTTP_X_INSTALLATION_ID": installation,
        "HTTP_X_CLIENT_PLATFORM": "ios",
        "HTTP_X_CLIENT_VERSION": "1.4.0",
        "HTTP_X_DEVICE_NAME": quote(DEVICE),
        "HTTP_USER_AGENT": "Acme/1.4.0 CFNetwork/1490 Darwin/23.2.0",
        **extra,
    }


class NativeTestCase(AccountsTestCase):
    """A verified member and an app client (every cookie mode on)."""

    tripaulx = COOKIES

    def setUp(self) -> None:
        """Create the member."""
        super().setUp()
        self.user = self.verified_user()

    def app(self, installation: str = INSTALL, access: str = "", **extra: str) -> Any:
        """Return a client that talks like the app (optionally with a bearer)."""
        client = self.anon_api_client()
        headers = app_headers(installation, **extra)
        if access:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {access}"
        client.credentials(**headers)
        return client

    def sign_in(self, client: Any = None, **verify: Any) -> dict[str, Any]:
        """Run login and the e-mailed second factor; return the session body."""
        client = client or self.app()
        body = {"email": self.user.email, "password": PASSWORD}
        challenge = client.post(LOGIN, body, format="json")
        assert challenge.status_code == 200, challenge.data
        if "access" in challenge.data:
            return dict(challenge.data)
        step = {"ticket": challenge.data["ticket"], "code": code_from_mail(), **verify}
        done = client.post(VERIFY, step, format="json")
        assert done.status_code == 200, done.data
        return dict(done.data)
