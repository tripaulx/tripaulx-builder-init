"""Sessions seen from the app: list, sign out this device, the others."""

from tripaulx.accounts.models import AuthSession, TrustedDevice
from tripaulx.accounts.services.tokens import tokens_for

from .helpers import DEVICE, ME, REFRESH, SESSIONS, NativeTestCase


class NativeSessionTests(NativeTestCase):
    def test_list_shows_web_and_native_and_marks_the_current_one(self):
        tokens_for(self.user)
        body = self.sign_in()
        resp = self.app(access=body["access"]).get(SESSIONS)
        assert resp.status_code == 200
        rows = {row["client_kind"]: row for row in resp.data["results"]}
        assert set(rows) == {"web", "ios"}
        assert rows["ios"]["current"] and not rows["web"]["current"]
        assert rows["ios"]["device_name"] == DEVICE

    def test_signing_out_this_device_from_the_web(self):
        app = self.sign_in(trust_device=True)
        web = tokens_for(self.user)
        browser = self.anon_api_client()
        browser.credentials(HTTP_AUTHORIZATION=f"Bearer {web['access']}")
        resp = browser.delete(f"/api/auth/sessions/{app['session']['id']}/")
        assert resp.status_code == 204
        refresh = self.app().post(REFRESH, {"refresh": app["refresh"]}, format="json")
        assert refresh.status_code == 401
        assert self.app(access=app["access"]).get(ME).status_code == 401
        # The phone is no longer trusted to skip the second factor.
        assert not TrustedDevice.objects.filter(is_active=True).exists()

    def test_the_app_signs_out_this_device(self):
        app = self.sign_in(trust_device=True)
        client = self.app(access=app["access"])
        resp = client.delete(f"{SESSIONS}{app['session']['id']}/")
        assert resp.status_code == 204 and not resp.cookies
        assert client.get(ME).status_code == 401
        again = self.app().post(REFRESH, {"refresh": app["refresh"]}, format="json")
        assert again.status_code == 401 and again.data["code"] == "session_revoked"
        assert not TrustedDevice.objects.filter(is_active=True).exists()

    def test_the_app_signs_out_another_device(self):
        web = tokens_for(self.user)
        app = self.sign_in()
        sid = AuthSession.objects.get(client_kind="web").pk
        resp = self.app(access=app["access"]).delete(f"{SESSIONS}{sid}/")
        assert resp.status_code == 204 and not resp.cookies
        assert self.me_with(web["access"]).status_code == 401

    def test_revoke_others_keeps_the_app(self):
        web = tokens_for(self.user)
        app = self.sign_in()
        client = self.app(access=app["access"])
        resp = client.post(f"{SESSIONS}revoke-others/", format="json")
        assert resp.status_code == 200
        assert resp.data == {"revoked": 1, "legacy_remaining": False}
        assert client.get(ME).status_code == 200
        assert self.me_with(web["access"]).status_code == 401

    def test_someone_elses_session_is_not_found(self):
        other = self.verified_user("bob@example.com")
        tokens_for(other)
        sid = AuthSession.objects.get(user=other).pk
        app = self.sign_in()
        resp = self.app(access=app["access"]).delete(f"{SESSIONS}{sid}/")
        assert resp.status_code == 404 and resp.data["code"] == "not_found"

    def me_with(self, access: str):
        """GET the current user with a browser bearer."""
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return client.get(ME)
