"""The three modes: what each hostname and each path means in each one."""

from django.core.exceptions import ImproperlyConfigured
from django.test import Client
import pytest

from tripaulx.tenants.services import routing

from .helpers import RoutingTestCase, routed


class SubdomainModeTests(RoutingTestCase):
    def test_the_prefix_means_nothing(self):
        self.public_workspace()
        resp = self.app_client().get(f"{self.root()}whoami/")
        assert resp.status_code == 404

    def test_the_hostname_still_selects_the_workspace(self):
        data = self.tenant_client().get("/whoami/").json()
        assert data["schema"] == self.tenant.schema_name


class BothModeTests(RoutingTestCase):
    def setUp(self):
        super().setUp()
        self.public_workspace()

    def test_path_works_on_a_public_hostname(self):
        with routed("both"):
            data = self.app_client().get(f"{self.root()}whoami/").json()
        assert data["schema"] == self.tenant.schema_name
        assert data["reverse"] == f"{self.root()}whoami/"

    def test_hostname_works_too(self):
        with routed("both"):
            data = self.tenant_client().get("/whoami/").json()
        assert data["schema"] == self.tenant.schema_name
        assert data["reverse"] == "/whoami/"

    def test_prefix_is_not_read_on_a_workspace_hostname(self):
        host = self.tenant.get_primary_domain().domain
        with routed("both"):
            resp = Client(HTTP_HOST=host).get(f"{self.root()}whoami/")
        assert resp.status_code == 404

    def test_public_path_on_a_public_hostname(self):
        with routed("both"):
            data = self.app_client().get("/whoami/").json()
        assert data["schema"] == "public"

    def test_unknown_hostname_is_not_served(self):
        with routed("both"):
            resp = Client(HTTP_HOST="nobody.sdk.test").get(f"{self.root()}whoami/")
        assert resp.status_code == 404


def test_unknown_mode_is_a_configuration_error():
    with routed("header"), pytest.raises(ImproperlyConfigured):
        routing.mode()


@pytest.mark.parametrize("prefix", ["", "/", "a/b"])
def test_prefix_must_be_one_segment(prefix):
    with (
        routed("path", WORKSPACE_PATH_PREFIX=prefix),
        pytest.raises(ImproperlyConfigured),
    ):
        routing.path_prefix()


def test_match_path_splits_prefix_id_and_rest():
    public_id = "0d3f6c1e-3a54-4d0c-9a0e-5a4a1c2b3d4e"
    with routed("path"):
        found = routing.match_path(f"/w/{public_id}/api/x/")
        root = routing.match_path(f"/w/{public_id}")
        assert routing.match_path("/api/x/") is None
        assert routing.match_path("/www/x/") is None
    assert (str(found.workspace_id), found.rest) == (public_id, "/api/x/")
    assert (str(root.workspace_id), root.rest) == (public_id, "/")
