"""Public pages served as Markdown to AI agents, on the same URL."""

from tripaulx.core.testing import TenantTestCase
from tripaulx.site.seo import register


class AgentMarkdownTests(TenantTestCase):
    def get(self, path, **headers):
        return self.tenant_client().get(path, **headers)

    def test_browsers_get_html_with_vary_and_link(self):
        response = self.get("/about/", HTTP_ACCEPT="text/html,*/*;q=0.8")
        assert response["Content-Type"].startswith("text/html")
        assert "Accept" in response["Vary"]
        assert '</llms.txt>; rel="describedby"' in response["Link"]
        assert b"Render: lazy" in response.content

    def test_accept_markdown_gets_the_page_as_markdown(self):
        response = self.get("/about/", HTTP_ACCEPT="text/markdown, text/html;q=0.5")
        text = response.content.decode()
        assert response.status_code == 200
        assert response["Content-Type"] == "text/markdown; charset=utf-8"
        assert text.startswith('---\ntitle: "About Acme"')
        assert "Render: full" in text  # every section rendered on the server
        assert int(response["x-markdown-tokens"]) == len(text) // 4
        assert "X-Robots-Tag" not in response  # same URL: the page stays indexable

    def test_html_preferred_on_a_tie_stays_html(self):
        response = self.get("/about/", HTTP_ACCEPT="text/html, text/markdown")
        assert response["Content-Type"].startswith("text/html")

    def test_mode_agent_and_md_suffix_are_noindex_variants(self):
        for path in ("/about/?mode=agent", "/about.md"):
            response = self.get(path)
            assert response["Content-Type"].startswith("text/markdown"), path
            assert response["X-Robots-Tag"] == "noindex"
            assert response["Link"].startswith(
                '<https://acme.example.com/about/>; rel="canonical"'
            )

    def test_md_suffix_of_an_unknown_page_is_a_markdown_404(self):
        response = self.get("/nowhere.md")
        assert response.status_code == 404

    def test_404_in_markdown_points_at_the_indexes(self):
        response = self.get("/missing/", HTTP_ACCEPT="text/markdown")
        text = response.content.decode()
        assert response.status_code == 404
        assert response["Content-Type"].startswith("text/markdown")
        assert "HTTP 404" in text and "/llms.txt)" in text and "/sitemap.xml)" in text

    def test_agent_note_opens_every_page(self):
        register("*", agent_note=lambda: "Official site: prices on each page.")
        text = self.get("/about/", HTTP_ACCEPT="text/markdown").content.decode()
        assert "---\n\nOfficial site: prices on each page.\n\n# About Acme" in text

    def test_api_admin_and_htmx_are_left_alone(self):
        api = self.get("/api/auth/config/", HTTP_ACCEPT="text/markdown")
        assert api["Content-Type"].startswith("application/json")
        fragment = self.get(
            "/about/", HTTP_ACCEPT="text/markdown", HTTP_HX_REQUEST="true"
        )
        assert fragment["Content-Type"].startswith("text/html")
        assert "Link" not in fragment

    def test_can_be_turned_off(self):
        off = {"BASE_DOMAIN": "sdk.test", "AGENT_MARKDOWN": False}
        with self.settings(TRIPAULX=off):
            response = self.get("/about/", HTTP_ACCEPT="text/markdown")
        assert response["Content-Type"].startswith("text/html")
        assert "Link" not in response
