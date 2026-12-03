"""Cookie mode of the central login and of the entry into a workspace."""

from django.test import override_settings
from rest_framework.test import APIClient

from tests.accounts.helpers import PASSWORD, code_from_mail
from tests.tenants.helpers import routed

from .helpers import APP, CODE, FORGET, START, WORKSPACES, CentralTestCase

CENTRAL_COOKIE = "tpsdk_central"
REFRESH_COOKIE = "tpsdk_refresh"
BIND_COOKIE = "tpsdk_pass_bind"
BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
ON = {**BASE, "CENTRAL_SESSION_COOKIE": True, "REFRESH_COOKIE": True}


class CentralCookieTests(CentralTestCase):
    def _prove(self):
        ticket = self.central("post", START, {"email": self.user.email}).data["ticket"]
        return self.central("post", CODE, {"ticket": ticket, "code": code_from_mail()})

    def _with_cookie(self, value: str, method: str, path: str, **headers: str):
        client = APIClient(HTTP_HOST=APP)
        client.cookies[CENTRAL_COOKIE] = value
        response = getattr(client, method)(path, format="json", **headers)
        from django.db import connection

        connection.set_tenant(self.tenant)
        return response

    def test_session_goes_in_a_cookie_limited_to_the_central_api(self):
        with override_settings(TRIPAULX=ON):
            resp = self._prove()
        assert "session" not in resp.data and resp.data["workspaces"]
        cookie = resp.cookies[CENTRAL_COOKIE]
        assert cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "Strict"
        assert cookie["path"] == "/api/central/"

    def test_cookie_opens_the_next_steps(self):
        with override_settings(TRIPAULX=ON):
            value = self._prove().cookies[CENTRAL_COOKIE].value
            assert self._with_cookie(value, "get", WORKSPACES).status_code == 200

    def test_cookie_from_another_origin_is_ignored(self):
        with override_settings(TRIPAULX=ON):
            value = self._prove().cookies[CENTRAL_COOKIE].value
            resp = self._with_cookie(
                value, "get", WORKSPACES, HTTP_ORIGIN="https://evil.example"
            )
        assert resp.status_code == 401

    def test_sign_out_clears_the_cookie(self):
        with override_settings(TRIPAULX=ON):
            value = self._prove().cookies[CENTRAL_COOKIE].value
            out = self._with_cookie(value, "post", FORGET)
            assert out.status_code == 204
            assert out.cookies[CENTRAL_COOKIE].value == ""
            assert self._with_cookie(value, "get", WORKSPACES).status_code == 401

    def test_cookie_is_not_read_when_the_option_is_off(self):
        value = self.prove()["session"]
        assert self._with_cookie(value, "get", WORKSPACES).status_code == 401

    def test_entering_sets_the_refresh_cookie_of_the_workspace(self):
        raw = self.entry_pass(self.signed_in()).data["entry_pass"]
        with override_settings(TRIPAULX=ON):
            resp = self.redeem(raw)
        assert resp.status_code == 200
        assert "access" in resp.data and "refresh" not in resp.data
        assert resp.cookies[REFRESH_COOKIE]["path"] == "/"

    def test_path_mode_scopes_the_refresh_cookie_to_the_workspace(self):
        root = f"/w/{self.workspace_id}/"
        with routed("path", REFRESH_COOKIE=True):
            session = self.prove()["session"]
            body = {"workspace": self.workspace_id, "password": PASSWORD}
            self.central("post", "/api/central/password/", body, session)
            issued = self.entry_pass(session)
            browser = APIClient(HTTP_HOST=APP)
            # The pass is bound to the browser that asked for it.
            browser.cookies[BIND_COOKIE] = issued.cookies[BIND_COOKIE].value
            raw = issued.data["entry_pass"]
            resp = browser.post(f"{root}api/auth/enter/", {"entry_pass": raw})
        assert resp.status_code == 200, resp.data
        assert resp.cookies[REFRESH_COOKIE]["path"] == root
