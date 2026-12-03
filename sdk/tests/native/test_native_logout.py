"""Native logout: by refresh token, with or without a bearer, everywhere."""

from tripaulx.accounts.models import AuthSession, TrustedDevice
from tripaulx.accounts.services.tokens import tokens_for

from .helpers import LOGOUT, ME, OTHER_INSTALL, REFRESH, NativeTestCase


class NativeLogoutTests(NativeTestCase):
    def test_logout_with_the_refresh_token_only(self):
        body = self.sign_in(trust_device=True)
        resp = self.app().post(LOGOUT, {"refresh": body["refresh"]}, format="json")
        assert resp.status_code == 204 and not resp.cookies
        session = AuthSession.objects.get(pk=body["session"]["id"])
        assert session.revoked_reason == "logout"
        assert self.app(access=body["access"]).get(ME).status_code == 401
        assert not TrustedDevice.objects.filter(is_active=True).exists()

    def test_an_expired_or_bad_bearer_does_not_block_the_logout(self):
        body = self.sign_in()
        client = self.app(access="not-a-token")
        resp = client.post(LOGOUT, {"refresh": body["refresh"]}, format="json")
        assert resp.status_code == 204
        refresh = self.app().post(REFRESH, {"refresh": body["refresh"]}, format="json")
        assert refresh.status_code == 401

    def test_a_token_of_another_installation_is_ignored(self):
        body = self.sign_in()
        resp = self.app(OTHER_INSTALL).post(
            LOGOUT, {"refresh": body["refresh"]}, format="json"
        )
        assert resp.status_code == 204
        assert AuthSession.objects.get(pk=body["session"]["id"]).revoked_at is None

    def test_everywhere_ends_every_session(self):
        web = tokens_for(self.user)
        body = self.sign_in()
        data = {"refresh": body["refresh"], "everywhere": True}
        assert self.app().post(LOGOUT, data, format="json").status_code == 204
        assert not AuthSession.objects.filter(revoked_at__isnull=True).exists()
        browser = self.anon_api_client()
        browser.credentials(HTTP_AUTHORIZATION=f"Bearer {web['access']}")
        assert browser.get(ME).status_code == 401

    def test_everywhere_needs_a_valid_credential(self):
        resp = self.app().post(LOGOUT, {"everywhere": True}, format="json")
        assert resp.status_code == 401 and resp.data["code"] == "not_authenticated"

    def test_leaving_without_anything_still_works(self):
        assert self.app().post(LOGOUT, {}, format="json").status_code == 204
