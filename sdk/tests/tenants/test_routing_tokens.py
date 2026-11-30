"""Path mode keeps the token rule: a JWT only works in its own workspace."""

from rest_framework.test import APIClient

from tripaulx.accounts.services.tokens import CLAIM_SCHEMA, refresh_for

from .helpers import APP, RoutingTestCase, routed

ME = "api/auth/me/"
REFRESH = "api/auth/token/refresh/"


class PathTokenTests(RoutingTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()

    def _client(self, access=None) -> APIClient:
        client = APIClient(HTTP_HOST=APP)
        if access is not None:
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return client

    def test_own_token_works_under_the_prefix(self):
        access = refresh_for(self.user).access_token
        with routed("path"):
            resp = self._client(access).get(f"{self.root()}{ME}")
        assert resp.status_code == 200
        assert resp.data["email"] == self.user.email

    def test_token_of_another_workspace_is_refused(self):
        access = refresh_for(self.user).access_token
        access[CLAIM_SCHEMA] = "other_workspace"
        with routed("path"):
            resp = self._client(access).get(f"{self.root()}{ME}")
        assert resp.status_code == 401

    def test_workspace_token_is_refused_on_the_public_schema(self):
        access = refresh_for(self.user).access_token
        with routed("path"):
            resp = self._client(access).get(f"/{ME}")
        assert resp.status_code == 401

    def test_refresh_of_another_workspace_does_not_renew(self):
        refresh = refresh_for(self.user)
        refresh[CLAIM_SCHEMA] = "other_workspace"
        with routed("path"):
            resp = self._client().post(
                f"{self.root()}{REFRESH}", {"refresh": str(refresh)}
            )
        assert resp.status_code == 401

    def test_own_refresh_renews_under_the_prefix(self):
        refresh = str(refresh_for(self.user))
        with routed("path"):
            resp = self._client().post(f"{self.root()}{REFRESH}", {"refresh": refresh})
        assert resp.status_code == 200
        assert "access" in resp.data
