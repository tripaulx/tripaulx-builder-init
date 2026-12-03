"""A stale bearer never turns an anonymous auth route into a 401."""

from .helpers import LOGIN, AccountsTestCase


class AnonymousRouteTests(AccountsTestCase):
    def _stale_client(self):
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION="Bearer expired.or.foreign")
        return client

    def test_login_ignores_a_stale_bearer(self):
        user = self.verified_user()
        body = {"email": user.email, "password": "wrong-password"}
        resp = self._stale_client().post(LOGIN, body, format="json")
        assert resp.status_code == 401
        assert resp.data["code"] == "invalid_credentials"

    def test_password_reset_ignores_a_stale_bearer(self):
        body = {"email": "nobody@example.com"}
        resp = self._stale_client().post("/api/auth/password/reset/", body)
        assert resp.status_code == 200

    def test_a_route_that_needs_the_bearer_still_checks_it(self):
        resp = self._stale_client().get("/api/auth/me/")
        assert resp.status_code == 401
        assert resp.data["code"] == "token_not_valid"
