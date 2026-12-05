"""robots.txt, sitemaps and llms.txt served from the registry."""

from datetime import date

from tripaulx.core.testing import TenantTestCase
from tripaulx.site.agents import Link, LlmsIndex
from tripaulx.site.seo import Robots, Sitemap, SitemapUrl, pages_sitemap, register


class Listings(Sitemap):
    def items(self):
        yield SitemapUrl(
            "/imoveis/casa-1/",
            lastmod=date(2026, 11, 3),
            alternates={"pt-br": "/imoveis/casa-1/", "en": "/en/homes/house-1/"},
            images=("/media/casa-1.jpg",),
        )
        yield SitemapUrl("/imoveis/casa-2/", lastmod=date(2026, 12, 1))


class SeoViewsTests(TenantTestCase):
    def get(self, path):
        return self.tenant_client().get(path)

    def test_default_robots_welcomes_search_and_blocks_training(self):
        response = self.get("/robots.txt")
        text = response.content.decode()
        assert response["Content-Type"].startswith("text/plain")
        signal = "Content-Signal: search=yes, ai-input=yes, ai-train=no"
        assert f"User-agent: *\n{signal}" in text
        assert "Disallow: /admin/" in text and "Disallow: /api/" in text
        assert "User-agent: ClaudeBot\nAllow: /" in text
        assert "User-agent: GPTBot\nDisallow: /" in text
        assert text.rstrip().endswith("/sitemap.xml")
        assert "Sitemap: http://" in text

    def test_registered_robots_adds_its_own_paths(self):
        register("*", robots=Robots(name="Acme Homes", extra_disallow=("/checkout/",)))
        text = self.get("/robots.txt").content.decode()
        assert text.startswith("# Acme Homes")
        assert "Disallow: /checkout/" in text

    def test_sitemap_index_and_sections(self):
        register("*", sitemaps={"pages": pages_sitemap((("/", "weekly", 1.0),))})
        register(self.tenant.schema_name, sitemaps={"listings": Listings})
        index = self.get("/sitemap.xml").content.decode()
        assert "/sitemaps/listings.xml</loc><lastmod>2026-12-01</lastmod>" in index
        assert "/sitemaps/pages.xml</loc></sitemap>" in index  # no invented date

        xml = self.get("/sitemaps/listings.xml").content.decode()
        assert 'xmlns:xhtml="http://www.w3.org/1999/xhtml"' in xml
        assert 'hreflang="en" href="http://' in xml
        assert "<image:loc>http://" in xml
        assert "<lastmod>2026-11-03</lastmod>" in xml

    def test_unknown_sitemap_is_404(self):
        assert self.get("/sitemaps/nope.xml").status_code == 404

    def test_llms_txt_only_when_registered(self):
        assert self.get("/llms.txt").status_code == 404
        assert self.get("/llms-full.txt").status_code == 404
        register(
            "*",
            llms=LlmsIndex(
                summary="Homes by the sea.",
                sections=[
                    ("Pages", [Link("About", "/about/", "who we are")]),
                    ("Empty", []),
                    ("Listings", lambda request: [Link("House 1", "/imoveis/casa-1/")]),
                ],
                title="Acme Homes",
            ),
        )
        text = self.get("/llms.txt").content.decode()
        assert text.startswith("# Acme Homes\n\n> Homes by the sea.")
        assert "## Pages\n\n- [About](http://" in text
        assert "/about/): who we are" in text
        assert "## Empty" not in text
        assert "- [House 1](http://" in text

    def test_section_llms_txt(self):
        register("*", llms_sections={"/blog/": lambda request: "# Blog guide\n"})
        assert self.get("/blog/llms.txt").content.decode() == "# Blog guide\n"
        assert self.get("/shop/llms.txt").status_code == 404
