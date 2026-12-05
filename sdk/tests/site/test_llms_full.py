"""llms-full.txt: the main pages rendered from inside, joined and cached."""

from unittest import mock

from tripaulx.core.testing import TenantTestCase
from tripaulx.site.agents import LlmsFull, render_markdown
from tripaulx.site.seo import register


class LlmsFullTests(TenantTestCase):
    def test_renders_the_pages_with_demoted_headings(self):
        register("*", llms_full=LlmsFull(("/about/", "/missing/"), title="Acme Homes"))
        response = self.tenant_client().get("/llms-full.txt")
        text = response.content.decode()
        assert response.status_code == 200
        assert text.startswith("# Acme Homes\n\n## About Acme\n\nURL: https://acme")
        assert "\n## About Acme\n" in text
        assert "Render: full" in text
        assert "missing" not in text  # a 404 page is skipped

    def test_the_document_is_cached_per_host(self):
        handler = LlmsFull(("/about/",))
        register("*", llms_full=handler)
        client = self.tenant_client()
        with mock.patch.object(handler, "build", wraps=handler.build) as build:
            client.get("/llms-full.txt")
            client.get("/llms-full.txt")
        assert build.call_count == 1

    def test_a_broken_page_is_skipped(self):
        response = self.tenant_client().get("/about/")
        request = response.wsgi_request
        target = "tripaulx.site.agents.render.resolve"
        with mock.patch(target, side_effect=RuntimeError):
            assert render_markdown(request, "/about/") is None
