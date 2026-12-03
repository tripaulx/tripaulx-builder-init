"""REFRESH_COOKIE: the refresh token lives in an HttpOnly cookie, not the body."""

from .helpers import LOGIN_VERIFY, ME, REFRESH, AccountsTestCase, code_from_mail

COOKIE = "tpsdk_refresh"
LOGOUT = "/api/auth/logout/"
BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}


class RefreshCookieTests(AccountsTestCase):
    tripaulx = {**BASE, "REFRESH_COOKIE": True}

    def setUp(self):
        super().setUp()
        self.user = self.verified_user()

    def _login(self):
        ticket = self.login(self.user).data["ticket"]
        return self.verify(ticket, code_from_mail())

    def _refresh(self, cookie: str, **headers: str):
        client = self.anon_api_client()
        client.cookies[COOKIE] = cookie
        return client.post(REFRESH, {}, format="json", **headers)

    def test_login_answers_without_the_refresh_token(self):
        resp = self._login()
        assert resp.status_code == 200
        assert "access" in resp.data and "refresh" not in resp.data

    def test_cookie_is_http_only_strict_and_scoped_to_the_workspace(self):
        cookie = self._login().cookies[COOKIE]
        assert cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "Strict"
        assert cookie["path"] == "/"
        assert int(cookie["max-age"]) == 12 * 3600

    def test_refresh_reads_the_cookie_and_rotates_it(self):
        first = self._login().cookies[COOKIE].value
        resp = self._refresh(first)
        assert resp.status_code == 200
        assert "access" in resp.data and "refresh" not in resp.data
        rotated = resp.cookies[COOKIE].value
        assert rotated and rotated != first
        # A second tab with the old cookie, inside the grace window, gets the
        # current generation again instead of signing everyone out.
        again = self._refresh(first)
        assert again.status_code == 200 and again.cookies[COOKIE].value

    def test_an_old_cookie_past_the_grace_window_ends_the_session(self):
        no_grace = {"SESSION_REUSE_GRACE_SECONDS": {"web": 0}}
        with self.settings(TRIPAULX={**self.tripaulx, **no_grace}):
            first = self._login().cookies[COOKIE].value
            rotated = self._refresh(first).cookies[COOKIE].value
            assert self._refresh(first).status_code == 401
            assert self._refresh(rotated).data["code"] == "session_revoked"

    def test_refresh_without_a_cookie(self):
        assert self._refresh("").status_code in (400, 401)

    def test_cookie_from_another_origin_is_ignored(self):
        cookie = self._login().cookies[COOKIE].value
        resp = self._refresh(cookie, HTTP_ORIGIN="https://evil.example")
        assert resp.status_code in (400, 401)

    def test_an_error_answer_leaves_the_cookie_alone(self):
        # The 400 body has a ``refresh`` field error; it used to be written
        # into the cookie, which overwrote the valid one and signed people out.
        cookie = self._login().cookies[COOKIE].value
        resp = self._refresh(cookie, HTTP_ORIGIN="https://evil.example")
        assert resp.status_code == 400
        assert COOKIE not in resp.cookies
        assert self._refresh(cookie).status_code == 200

    def test_cookie_from_the_own_origin_is_used(self):
        cookie = self._login().cookies[COOKIE].value
        host = self.tenant.get_primary_domain().domain
        assert self._refresh(cookie, HTTP_ORIGIN=f"http://{host}").status_code == 200

    def test_logout_blacklists_and_clears_the_cookie(self):
        resp = self._login()
        cookie = resp.cookies[COOKIE].value
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        client.cookies[COOKIE] = cookie
        out = client.post(LOGOUT, {}, format="json")
        assert out.status_code == 204
        assert out.cookies[COOKIE].value == ""
        assert self._refresh(cookie).status_code == 401

    def test_the_access_token_still_works_as_a_bearer(self):
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self._login().data['access']}")
        assert client.get(ME).status_code == 200


class DefaultModeTests(AccountsTestCase):
    def test_refresh_stays_in_the_body_and_no_cookie_is_set(self):
        user = self.verified_user()
        ticket = self.login(user).data["ticket"]
        resp = self.anon_api_client().post(
            LOGIN_VERIFY, {"ticket": ticket, "code": code_from_mail()}, format="json"
        )
        assert "refresh" in resp.data
        assert COOKIE not in resp.cookies

    def test_a_cookie_is_not_read_when_the_option_is_off(self):
        user = self.verified_user()
        from tripaulx.accounts.services.tokens import refresh_for

        client = self.anon_api_client()
        client.cookies[COOKIE] = str(refresh_for(user))
        assert client.post(REFRESH, {}, format="json").status_code == 400
