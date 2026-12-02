"""The catch-all that serves the built front end on both URLconfs."""

import os
from pathlib import Path
import tempfile

from django.test import Client, override_settings

from tests.tenants.helpers import APP, RoutingTestCase, routed
from tripaulx.core import spa
from tripaulx.core.checks import spa_index_outside_static

HTML = "<!doctype html><title>app</title>"


class SpaTests(RoutingTestCase):
    def setUp(self) -> None:
        """Write an index.html the catch-all can serve."""
        super().setUp()
        self.public_workspace()
        folder = tempfile.mkdtemp()
        self.index = Path(folder) / "index.html"
        self.index.write_text(HTML, encoding="utf-8")

    def options(self, **extra):
        return {"SPA_INDEX": str(self.index), **extra}

    def test_path_mode_serves_the_page_under_the_workspace_and_outside(self):
        with routed("path", **self.options()):
            inside = self.app_client().get(f"{self.root()}settings/team")
            outside = self.app_client().get("/login")
        for response in (inside, outside):
            assert response.status_code == 200
            assert response.content.decode() == HTML
            assert response["Cache-Control"] == "no-cache"
        policy = inside["Content-Security-Policy"]
        assert "script-src 'self';" in policy
        assert "connect-src 'self';" in policy
        assert "frame-ancestors 'none'" in policy

    def test_subdomain_mode_lets_the_page_reach_the_workspace_origins(self):
        with routed("subdomain", **self.options()):
            response = Client(HTTP_HOST=APP).get("/")
        assert response.status_code == 200
        assert (
            "connect-src 'self' http://*.sdk.test;"
            in (response["Content-Security-Policy"])
        )

    def test_api_admin_and_probes_are_never_the_page(self):
        with routed("path", **self.options()):
            client = self.app_client()
            for path in ("/api/nope/", "/api", f"{self.root()}api/nope/", "/admin"):
                response = client.get(path)
                assert response.content.decode() != HTML, path
            assert client.get("/healthz/").json() == {"status": "ok"}

    def test_off_without_an_index_and_read_only(self):
        with routed("path"):
            assert self.app_client().get("/login").status_code == 404
        with routed("path", SPA_INDEX=str(self.index.with_name("missing.html"))):
            assert self.app_client().get("/login").status_code == 404
        with routed("path", **self.options()):
            assert self.app_client().post("/login").status_code == 405

    def test_the_policy_can_be_replaced_or_turned_off(self):
        custom = {"default-src": ("'self'",), "img-src": ("'self'", "https:")}
        with routed("path", **self.options(SPA_CSP=custom)):
            replaced = self.app_client().get("/")
        assert replaced["Content-Security-Policy"] == (
            "default-src 'self'; img-src 'self' https:"
        )
        with routed("path", **self.options(SPA_CSP={})):
            assert "Content-Security-Policy" not in self.app_client().get("/")

    def test_a_new_build_is_picked_up(self):
        with routed("path", **self.options()):
            assert spa.read_index() == HTML
            self.index.write_text("<p>v2</p>", encoding="utf-8")
            stat = self.index.stat()
            os.utime(self.index, (stat.st_atime, stat.st_mtime + 5))
            assert spa.read_index() == "<p>v2</p>"

    def test_the_page_must_not_be_a_static_file_too(self):
        folder = self.index.parent
        assets = folder / "assets"
        assets.mkdir()
        with routed("path", **self.options()):
            with override_settings(STATICFILES_DIRS=[("app", str(folder))]):
                warnings = spa_index_outside_static()
            with override_settings(STATICFILES_DIRS=[str(folder)]):
                assert [w.id for w in spa_index_outside_static()] == ["tripaulx.W001"]
            with override_settings(STATICFILES_DIRS=[("app/assets", str(assets))]):
                assert spa_index_outside_static() == []
        assert [w.id for w in warnings] == ["tripaulx.W001"]
