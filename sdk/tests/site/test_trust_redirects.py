"""The English paths agents try (/about, /privacy) lead to the real pages."""

import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.site.agents.trust import target


class TrustRedirectTests(TenantTestCase):
    @pytest.fixture(autouse=True)
    def _aliases(self, settings):
        settings.TRIPAULX = {
            **settings.TRIPAULX,
            "AGENT_TRUST_ALIASES": {
                "*": {"about": "/sobre/", "privacy": "/privacidade/"},
                self.tenant.schema_name: {"about": "/quem-somos/"},
            },
        }

    def test_redirects_with_or_without_slash_keeping_the_query(self):
        client = self.tenant_client()
        response = client.get("/privacy?ref=agent")
        assert response.status_code == 301
        assert response["Location"] == "/privacidade/?ref=agent"
        assert client.get("/privacy/")["Location"] == "/privacidade/"

    def test_the_schema_entry_wins(self):
        assert self.tenant_client().get("/about/")["Location"] == "/quem-somos/"
        assert target("/about/", "other") == "/sobre/"

    def test_unknown_paths_posts_and_fragments_pass(self):
        client = self.tenant_client()
        assert client.get("/contact/").status_code == 404
        assert client.post("/privacy/").status_code != 301
        assert client.get("/privacy/", HTTP_HX_REQUEST="true").status_code != 301
        boosted = client.get(
            "/privacy/", HTTP_HX_REQUEST="true", HTTP_HX_BOOSTED="true"
        )
        assert boosted.status_code == 301
