"""In cookie mode a pass only redeems in the browser that asked for it."""

from django.db import connection
from django.test import override_settings
from rest_framework.test import APIClient

from tests.tenants.helpers import routed
from tripaulx.central.models import EntryPass

from .helpers import APP, ENTER, REDEEM, CentralTestCase

BIND = "tpsdk_pass_bind"
BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
COOKIE_MODE = {**BASE, "REFRESH_COOKIE": True}


class PassBindingTests(CentralTestCase):
    def setUp(self):
        super().setUp()
        self.session = self.signed_in()

    def _ask(self, nonce: str = "", session: str = ""):
        """Ask for the pass, as a browser holding ``nonce`` (if any)."""
        client = APIClient(HTTP_HOST=APP)
        client.credentials(HTTP_X_CENTRAL_SESSION=session or self.session)
        if nonce:
            client.cookies[BIND] = nonce
        body = {"workspace": self.workspace_id}
        response = client.post(ENTER, body, format="json")
        connection.set_tenant(self.tenant)
        return response

    def _redeem(self, raw: str, nonce: str = ""):
        client = self.anon_api_client()
        if nonce:
            client.cookies[BIND] = nonce
        return client.post(REDEEM, {"entry_pass": raw}, format="json")

    def test_the_pass_comes_with_an_httponly_nonce_cookie(self):
        with override_settings(TRIPAULX=COOKIE_MODE):
            issued = self._ask()
        cookie = issued.cookies[BIND]
        assert cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "Strict"
        assert cookie["path"] == "/" and cookie["domain"] == "sdk.test"
        assert cookie.value not in str(issued.data)
        stored = EntryPass.objects.get()
        assert stored.bind_hash and stored.bind_hash != cookie.value

    def test_another_browser_is_refused_and_the_pass_is_burned(self):
        with override_settings(TRIPAULX=COOKIE_MODE):
            issued = self._ask()
            nonce = issued.cookies[BIND].value
            raw = issued.data["entry_pass"]
            refused = self._redeem(raw)
            assert refused.status_code == 401
            assert refused.data["code"] == "pass_refused"
            assert self._redeem(raw, "forged").status_code == 401
            assert self._redeem(raw, nonce).status_code == 401

    def test_the_same_browser_redeems_it(self):
        with override_settings(TRIPAULX=COOKIE_MODE):
            issued = self._ask()
            nonce = issued.cookies[BIND].value
            resp = self._redeem(issued.data["entry_pass"], nonce)
        assert resp.status_code == 200, resp.data
        assert "access" in resp.data

    def test_a_later_pass_reuses_the_browser_nonce(self):
        with override_settings(TRIPAULX=COOKIE_MODE):
            first = self._ask()
            nonce = first.cookies[BIND].value
            second = self._ask(nonce)
            assert second.cookies[BIND].value == nonce
            for issued in (first, second):
                raw = issued.data["entry_pass"]
                assert self._redeem(raw, nonce).status_code == 200

    def test_a_value_planted_by_a_script_is_not_reused(self):
        with override_settings(TRIPAULX=COOKIE_MODE):
            issued = self._ask("planted-by-a-script")
            value = issued.cookies[BIND].value
            assert value != "planted-by-a-script"
            raw = issued.data["entry_pass"]
            assert self._redeem(raw, "planted-by-a-script").status_code == 401
            again = self._ask("planted-by-a-script")
            assert self._redeem(again.data["entry_pass"], value).status_code == 401

    def test_a_value_issued_to_another_session_is_not_reused(self):
        with override_settings(TRIPAULX=COOKIE_MODE):
            theirs = self._ask().cookies[BIND].value
            mine = self._ask(theirs, session=self.signed_in())
            assert mine.cookies[BIND].value != theirs
            assert self._redeem(mine.data["entry_pass"], theirs).status_code == 401

    def test_body_mode_is_not_bound(self):
        issued = self._ask()
        assert BIND not in issued.cookies
        assert EntryPass.objects.get().bind_hash == ""
        assert self._redeem(issued.data["entry_pass"]).status_code == 200

    def test_a_custom_domain_out_of_reach_is_not_bound(self):
        with routed("both", REFRESH_COOKIE=True):
            issued = self._ask()
            assert BIND not in issued.cookies
            assert self._redeem(issued.data["entry_pass"]).status_code == 200

    def test_path_mode_cookie_is_host_only(self):
        with routed("path", REFRESH_COOKIE=True):
            cookie = self._ask().cookies[BIND]
        assert cookie["domain"] == "" and cookie["path"] == "/"
