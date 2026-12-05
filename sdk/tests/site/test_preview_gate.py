"""Pre-launch gate: coming soon, the access code, noindex everywhere."""

import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.site import gate

CODE = "482913"


class PreviewGateTests(TenantTestCase):
    @pytest.fixture(autouse=True)
    def _gate(self, settings):
        settings.TRIPAULX = {
            **settings.TRIPAULX,
            "PREVIEW_MODE": True,
            "PREVIEW_CODE": CODE,
            "PREVIEW_INDEXABLE_PATHS": ("/whoami/",),
        }

    def test_visitors_see_coming_soon_and_noindex(self):
        response = self.tenant_client().get("/about/")
        assert response.status_code == 200
        assert b"Coming soon" in response.content
        assert b"About Acme" not in response.content
        assert "no-store" in response["Cache-Control"]
        assert response["X-Robots-Tag"] == "noindex, nofollow"

    def test_the_right_code_unlocks_and_strips_the_parameter(self):
        client = self.tenant_client()
        form = client.get("/about/?preview&x=1")
        assert b'name="code"' in form.content
        response = client.post("/about/?preview&x=1", {"code": CODE})
        assert response.status_code == 302 and response["Location"] == "/about/?x=1"
        cookie = response.cookies[gate.COOKIE]
        assert cookie["httponly"] and CODE not in cookie.value
        page = client.get("/about/")
        assert b"About Acme" in page.content
        assert page["X-Robots-Tag"] == "noindex, nofollow"

    def test_a_wrong_code_and_the_attempt_limit(self):
        client = self.tenant_client()
        wrong = client.post("/about/?preview", {"code": "000000"})
        assert b"Wrong code" in wrong.content
        for _ in range(gate._ATTEMPTS):
            client.post("/about/?preview", {"code": "000000"})
        blocked = client.post("/about/?preview", {"code": CODE})
        assert blocked.status_code == 200 and gate.COOKIE not in blocked.cookies

    def test_changing_the_code_revokes_access(self):
        client = self.tenant_client()
        client.post("/about/?preview", {"code": CODE})
        with self.settings(TRIPAULX={**self._settings(), "PREVIEW_CODE": "771100"}):
            assert b"Coming soon" in client.get("/about/").content

    def test_indexable_paths_api_and_robots(self):
        client = self.tenant_client()
        public = client.get("/whoami/")
        assert public.status_code == 200 and "X-Robots-Tag" not in public
        assert client.get("/api/auth/config/").status_code == 200
        robots = client.get("/robots.txt").content.decode()
        assert robots == "User-agent: *\nAllow: /whoami/$\nDisallow: /\n"

    def test_only_listed_schemas(self):
        other = {**self._settings(), "PREVIEW_SCHEMAS": ("other",)}
        with self.settings(TRIPAULX=other):
            assert b"About Acme" in self.tenant_client().get("/about/").content

    def _settings(self):
        from django.conf import settings

        return dict(settings.TRIPAULX)
