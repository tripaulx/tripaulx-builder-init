"""Static properties of every native route: no cookie in, no cookie out."""

from __future__ import annotations

from collections.abc import Iterator
import uuid

from django.db import connection
from rest_framework.test import APIClient

from tests.central.helpers import APP
from tripaulx.accounts.api import urls_native
from tripaulx.accounts.services.tokens import tokens_for
from tripaulx.central.api import urls_native as central_native
from tripaulx.central.api import urls_native_workspace

from .central_helpers import NativeCentralTestCase
from .helpers import app_headers

METHODS = ("get", "post", "delete")


def routes(module: object, prefix: str) -> Iterator[tuple[str, str]]:
    """Yield ``(path, method)`` of every route of a native URLconf."""
    for pattern in module.urlpatterns:  # type: ignore[attr-defined]
        route = str(pattern.pattern).replace("<uuid:pk>", str(uuid.uuid4()))
        view = pattern.callback.view_class
        for method in METHODS:
            if hasattr(view, method):
                yield f"{prefix}{route}", method


WORKSPACE = [
    *routes(urls_native, "/api/native/v1/auth/"),
    *routes(urls_native_workspace, "/api/native/v1/auth/"),
]
CENTRAL = list(routes(central_native, "/api/native/v1/central/"))


class NoCookieTests(NativeCentralTestCase):
    def _jar(self, client: APIClient) -> None:
        """Fill the client's jar with every cookie a browser could hold."""
        client.cookies["tpsdk_refresh"] = tokens_for(self.user)["refresh"]
        client.cookies["tpsdk_central"] = "x" * 43
        client.cookies["tpsdk_central_device"] = "y" * 43
        client.cookies["tpsdk_pass_bind"] = "z" * 43

    def test_no_route_sets_a_cookie(self):
        assert len(WORKSPACE) >= 12 and len(CENTRAL) >= 7
        for path, method in WORKSPACE:
            client = self.anon_api_client()
            client.credentials(**app_headers())
            self._jar(client)
            response = getattr(client, method)(path, {}, format="json")
            assert not response.cookies, (path, method)
        for path, method in CENTRAL:
            client = APIClient(HTTP_HOST=APP)
            client.credentials(**app_headers())
            self._jar(client)
            response = getattr(client, method)(path, {}, format="json")
            connection.set_tenant(self.tenant)
            assert not response.cookies, (path, method)
            assert response.status_code != 500, (path, method)

    def test_every_route_refuses_browsers(self):
        for path, method in WORKSPACE:
            client = self.anon_api_client()
            headers = app_headers(HTTP_SEC_FETCH_MODE="cors")
            response = getattr(client, method)(path, {}, format="json", **headers)
            assert response.status_code == 403, (path, method)
            assert response.data["code"] == "browser_not_allowed"
