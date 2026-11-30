"""The same login when workspaces are routed by path, end to end."""

from rest_framework.test import APIClient

from tests.accounts.helpers import PASSWORD
from tests.tenants.helpers import routed

from .helpers import APP, ENTER, PASSWORD_URL, CentralTestCase


class PathModeTests(CentralTestCase):
    def test_login_and_entry_on_one_hostname(self):
        root = f"http://{APP}/w/{self.workspace_id}"
        with routed("path"):
            data = self.prove()
            assert data["workspaces"][0]["url"] == root
            session = data["session"]
            body = {"workspace": self.workspace_id, "password": PASSWORD}
            assert self.central("post", PASSWORD_URL, body, session).status_code == 200
            issued = self.central(
                "post", ENTER, {"workspace": self.workspace_id}, session
            )
            assert issued.data["enter_url"] == f"{root}/api/auth/enter/"
            path = issued.data["enter_url"].removeprefix(f"http://{APP}")
            client = APIClient(HTTP_HOST=APP)
            resp = client.post(path, {"entry_pass": issued.data["entry_pass"]})
            assert resp.status_code == 200, resp.data
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
            me = client.get(f"/w/{self.workspace_id}/api/auth/me/")
            assert me.status_code == 200
            assert me.data["email"] == self.user.email

    def test_central_paths_stay_on_the_public_schema(self):
        with routed("path"):
            inside = APIClient(HTTP_HOST=APP).post(
                f"/w/{self.workspace_id}/api/central/start/", {"email": "a@example.com"}
            )
        assert inside.status_code == 404
