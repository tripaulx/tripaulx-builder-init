"""Path mode: the workspace comes from ``/w/<public id>/`` on one hostname."""

from uuid import uuid4

from django.urls import get_script_prefix

from tripaulx.tenants.models import Workspace

from .helpers import RoutingTestCase, routed


class PathRoutingTests(RoutingTestCase):
    def test_prefixed_path_answers_in_the_workspace_schema(self):
        with routed("path"):
            resp = self.app_client().get(f"{self.root()}whoami/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["schema"] == self.tenant.schema_name
        assert data["path"] == f"{self.root()}whoami/"
        assert data["path_info"] == "/whoami/"

    def test_reverse_keeps_the_workspace_prefix(self):
        with routed("path"):
            data = self.app_client().get(f"{self.root()}whoami/").json()
        assert data["reverse"] == f"{self.root()}whoami/"

    def test_script_prefix_is_restored_after_the_response(self):
        with routed("path"):
            self.app_client().get(f"{self.root()}whoami/")
        assert get_script_prefix() == "/"

    def test_path_outside_the_prefix_is_the_public_schema(self):
        with routed("path"):
            data = self.app_client().get("/whoami/").json()
        assert data["schema"] == "public"
        assert data["reverse"] == "/whoami/"

    def test_any_hostname_reaches_the_workspace(self):
        with routed("path", APP_HOST="app.sdk.test"):
            resp = self.app_client().get(f"{self.root()}whoami/", HTTP_HOST="other")
        assert resp.json()["schema"] == self.tenant.schema_name

    def test_custom_prefix(self):
        with routed("path", WORKSPACE_PATH_PREFIX="/org/"):
            resp = self.app_client().get(f"/org/{self.tenant.public_id}/whoami/")
            old = self.app_client().get(f"{self.root()}whoami/")
        assert resp.json()["schema"] == self.tenant.schema_name
        assert old.status_code == 404


class PathRefusalTests(RoutingTestCase):
    """Unknown, malformed and inactive ids all get the same 404."""

    def _status(self, key: str) -> int:
        with routed("path"):
            return self.app_client().get(f"/w/{key}/whoami/").status_code

    def test_unknown_id(self):
        assert self._status(str(uuid4())) == 404

    def test_malformed_id(self):
        assert self._status("not-an-id") == 404
        assert self._status(self.tenant.schema_name) == 404

    def test_only_the_canonical_form_of_the_id(self):
        assert self._status(self.tenant.public_id.hex) == 404
        assert self._status(str(self.tenant.public_id).upper()) == 404

    def test_inactive_workspace(self):
        Workspace.objects.filter(pk=self.tenant.pk).update(is_active=False)
        assert self._status(str(self.tenant.public_id)) == 404

    def test_the_public_schema_is_never_a_destination(self):
        public = self.public_workspace()
        assert self._status(str(public.public_id)) == 404
