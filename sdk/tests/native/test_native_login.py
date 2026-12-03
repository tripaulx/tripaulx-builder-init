"""A full native login: no cookie in or out, tokens and lifetimes in the body."""

from tests.accounts.helpers import LOGIN as WEB_LOGIN
from tests.accounts.helpers import PASSWORD
from tripaulx.accounts.models import AuthSession
from tripaulx.vault.pii.index import index

from .helpers import (
    DEVICE,
    INSTALL,
    LOGIN,
    ME,
    OTHER_INSTALL,
    REFRESH,
    NativeTestCase,
)


class NativeLoginTests(NativeTestCase):
    def test_login_with_second_factor_never_touches_a_cookie(self):
        client = self.app()
        body = self.sign_in(client)
        assert body["token_type"] == "Bearer"
        assert body["access_expires_in"] == 15 * 60
        assert 30 * 24 * 3600 - 1 <= body["refresh_expires_in"] <= 30 * 24 * 3600
        assert body["user"]["email"] == self.user.email
        assert body["access"] and body["refresh"]
        assert not client.cookies  # nothing was ever set
        session = AuthSession.objects.get(pk=body["session"]["id"])
        assert (session.client_kind, session.method) == ("ios", "email")
        assert session.device_name == DEVICE and session.app_version == "1.4.0"
        # The installation id is stored only as its blind index.
        assert session.installation == index(INSTALL, "installation")
        assert INSTALL not in session.installation

    def test_session_lasts_ninety_days_at_most(self):
        body = self.sign_in()
        session = AuthSession.objects.get(pk=body["session"]["id"])
        age = session.expires_at - session.created_at
        assert round(age.total_seconds() / 86400) == 90
        assert body["session"]["expires_at"] == session.expires_at

    def test_access_token_works_on_every_bearer_route(self):
        body = self.sign_in()
        me = self.app(access=body["access"]).get(ME)
        assert me.status_code == 200 and me.data["email"] == self.user.email

    def test_refresh_rotates_in_the_body_only(self):
        client = self.app()
        first = self.sign_in(client)
        resp = client.post(REFRESH, {"refresh": first["refresh"]}, format="json")
        assert resp.status_code == 200
        assert resp.data["refresh"] != first["refresh"]
        assert resp.data["session"]["id"] == first["session"]["id"]
        assert resp.data["access_expires_in"] == 15 * 60
        assert not resp.cookies and not client.cookies

    def test_trusted_device_skips_the_code_on_the_same_installation_only(self):
        token = self.sign_in(trust_device=True)["device_token"]
        login = {"email": self.user.email, "password": PASSWORD, "device_token": token}
        assert "access" in self.app().post(LOGIN, login, format="json").data
        elsewhere = self.app(OTHER_INSTALL).post(LOGIN, login, format="json")
        assert elsewhere.data["mfa_required"] is True
        # A browser cannot use the app's device token either.
        web = self.anon_api_client().post(WEB_LOGIN, login, format="json")
        assert web.data["mfa_required"] is True

    def test_device_label_defaults_to_the_device_name(self):
        from tripaulx.accounts.models import TrustedDevice

        self.sign_in(trust_device=True)
        device = TrustedDevice.objects.get(user=self.user)
        assert device.device_label == DEVICE
        assert device.installation == index(INSTALL, "installation")
