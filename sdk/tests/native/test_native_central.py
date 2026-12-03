"""Central login from the app: start, code, password, pass, redemption."""

from tripaulx.accounts.models import AuthSession

from .central_helpers import NativeCentralTestCase
from .helpers import BASE, ENTER, ON, OTHER_INSTALL, app_headers


class NativeCentralTests(NativeCentralTestCase):
    def test_the_whole_way_into_a_workspace(self):
        session = self.app_signed_in()["session"]
        found = self.app_central("get", "workspaces/", session=session)
        assert found.data["workspaces"][0]["unlocked"] is True
        issued = self.app_pass(session)
        assert issued.status_code == 200
        assert issued.data["enter_url"].endswith("/api/native/v1/auth/enter/")
        raw = issued.data["entry_pass"]
        resp = self.redeem_native(raw)
        assert resp.status_code == 200, resp.data
        assert resp.data["token_type"] == "Bearer" and not resp.cookies
        row = AuthSession.objects.get(pk=resp.data["session"]["id"])
        assert (row.client_kind, row.method) == ("ios", "central")

    def test_a_native_pass_works_only_in_the_app_that_asked(self):
        raw = self.app_pass(self.app_signed_in()["session"]).data["entry_pass"]
        resp = self.redeem_native(raw, OTHER_INSTALL)
        assert resp.status_code == 401 and resp.data["code"] == "pass_refused"
        # Burned: the right app cannot use it afterwards either.
        assert self.redeem_native(raw).status_code == 401

    def test_a_native_pass_is_refused_by_the_web_route(self):
        raw = self.app_pass(self.app_signed_in()["session"]).data["entry_pass"]
        resp = self.redeem(raw)
        assert resp.status_code == 401 and resp.data["code"] == "pass_refused"

    def test_a_web_pass_is_refused_by_the_native_route(self):
        with self.settings(TRIPAULX=BASE):
            raw = self.entry_pass(self.signed_in()).data["entry_pass"]
        resp = self.redeem_native(raw)
        assert resp.status_code == 401 and resp.data["code"] == "pass_refused"

    def test_a_session_works_only_for_the_client_that_opened_it(self):
        session = self.app_signed_in()["session"]
        other = self.app_central(
            "get", "workspaces/", session=session, installation=OTHER_INSTALL
        )
        assert other.status_code == 401 and other.data["code"] == "session_expired"
        web = self.central("get", "/api/central/workspaces/", session=session)
        assert web.status_code == 401
        with self.settings(TRIPAULX=ON):  # body mode: the web gets the token
            web_session = self.prove()["session"]
            native = self.app_central("get", "workspaces/", session=web_session)
        assert native.status_code == 401

    def test_trusted_device_skips_the_code_for_the_same_app_only(self):
        token = self.app_signed_in(trust_device=True)["device_token"]
        start = {"email": self.user.email, "device_token": token}
        again = self.app_central("post", "start/", start)
        assert again.data["trusted_device"] is True and again.data["session"]
        elsewhere = self.app_central(
            "post", "start/", start, installation=OTHER_INSTALL
        )
        assert "ticket" in elsewhere.data
        web = self.central("post", "/api/central/start/", start)
        assert "ticket" in web.data

    def test_the_central_cookie_is_never_read(self):
        session = self.app_signed_in()["session"]
        from django.db import connection
        from rest_framework.test import APIClient

        client = APIClient(HTTP_HOST="sdk.test")
        client.credentials(**app_headers())
        client.cookies["tpsdk_central"] = session
        resp = client.get("/api/native/v1/central/workspaces/")
        connection.set_tenant(self.tenant)
        assert resp.status_code == 401 and resp.data["code"] == "session_expired"

    def redeem_native(self, raw: str, installation: str | None = None):
        """Hand a pass to the workspace's native route."""
        client = self.anon_api_client()
        headers = app_headers(installation) if installation else app_headers()
        return client.post(ENTER, {"entry_pass": raw}, format="json", **headers)
