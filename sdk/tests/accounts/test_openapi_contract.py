"""Real answers of the auth endpoints fit their documented responses."""

from tests.openapi_helpers import assert_documented
from tripaulx.accounts.api.serializers import UserSerializer
from tripaulx.accounts.api.serializers.config import AuthConfigResponse
from tripaulx.accounts.api.serializers.mfa import (
    RecoveryCodesLeftResponse,
    RecoveryCodesResponse,
)
from tripaulx.accounts.api.serializers.responses import (
    LoginResponse,
    PasswordChangedResponse,
    SessionResponse,
    TokenPairResponse,
)

from .helpers import PASSWORD, REFRESH, AccountsTestCase, code_from_mail


class AuthContractTests(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.verified_user()

    def test_login_and_verify(self):
        challenge = self.login(self.user)
        assert challenge.status_code == 200
        assert_documented(LoginResponse, challenge.data)
        session = self.verify(
            challenge.data["ticket"], code_from_mail(), trust_device=True
        )
        assert session.status_code == 200, session.data
        assert_documented(LoginResponse, session.data)
        assert_documented(SessionResponse, session.data)

    def test_refresh(self):
        from tripaulx.accounts.services.tokens import refresh_for

        body = {"refresh": str(refresh_for(self.user))}
        resp = self.anon_api_client().post(REFRESH, body, format="json")
        assert resp.status_code == 200
        assert_documented(TokenPairResponse, resp.data)

    def test_password_change(self):
        body = {
            "current_password": PASSWORD,
            "new_password": "another-strong-password-77",
            "new_password_confirm": "another-strong-password-77",
        }
        client = self.api_client(self.user)
        resp = client.post("/api/auth/password/change/", body, format="json")
        assert resp.status_code == 200, resp.data
        assert_documented(PasswordChangedResponse, resp.data)

    def test_config(self):
        resp = self.anon_api_client().get("/api/auth/config/")
        assert_documented(AuthConfigResponse, resp.data)

    def test_second_factor_settings(self):
        client = self.api_client(self.user)
        left = client.get("/api/auth/mfa/recovery-codes/")
        assert_documented(RecoveryCodesLeftResponse, left.data)
        made = client.post("/api/auth/mfa/recovery-codes/", {}, format="json")
        assert made.status_code == 201
        assert_documented(RecoveryCodesResponse, made.data)
        toggle = client.post(
            "/api/auth/passkey/password-login/", {"disabled": False}, format="json"
        )
        assert toggle.status_code == 200
        assert_documented(UserSerializer, toggle.data)
