"""Redirects of the old site: normalisation, lookup on 404, cache, hits."""

import pytest

from tripaulx.core.testing import TenantTestCase
from tripaulx.site.models import Redirect
from tripaulx.site.redirects import lookup, normalize


@pytest.mark.parametrize(
    ("value", "key"),
    [
        ("https://www.old.example.com/Quem-Somos/", "/quem-somos"),
        ("/page.php?id=12", "/page.php?id=12"),
        ("contato", "/contato"),
        ("https://old.example.com", "/"),
        ("/", "/"),
    ],
)
def test_normalize(value, key):
    assert normalize(value) == key


class RedirectTests(TenantTestCase):
    def test_a_404_of_an_old_url_redirects_and_counts(self):
        old = "https://old.example.com/Quem-Somos/"
        Redirect.objects.create(source=old, target="/sobre/")
        response = self.tenant_client().get("/quem-somos")
        assert response.status_code == 301 and response["Location"] == "/sobre/"
        row = Redirect.objects.get()
        assert row.source == "/quem-somos" and row.hits == 1 and row.last_hit_at

    def test_existing_pages_are_never_redirected(self):
        Redirect.objects.create(source="/about/", target="/elsewhere/")
        assert self.tenant_client().get("/about/").status_code == 200

    def test_query_entries_and_carrying_the_query(self):
        Redirect.objects.create(source="/page.php?id=12", target="/products/12/")
        Redirect.objects.create(source="/page.php", target="/products/")
        Redirect.objects.create(source="/promo", target="/ofertas/", permanent=False)
        client = self.tenant_client()
        assert client.get("/page.php?id=12")["Location"] == "/products/12/"
        assert client.get("/page.php?id=99")["Location"] == "/products/?id=99"
        temporary = client.get("/promo?utm_source=x")
        assert temporary.status_code == 302
        assert temporary["Location"] == "/ofertas/?utm_source=x"

    def test_changes_and_deletes_reach_the_cache(self):
        row = Redirect.objects.create(source="/old", target="/new-1/")
        assert lookup("/old") == ("/new-1/", True)
        row.target = "/new-2/"
        row.save()
        assert lookup("/old") == ("/new-2/", True)
        row.delete()
        assert lookup("/old") is None
        assert self.tenant_client().get("/old").status_code == 404

    def test_api_paths_and_posts_are_not_looked_up(self):
        Redirect.objects.create(source="/api/v0/thing", target="/x/")
        client = self.tenant_client()
        assert client.get("/api/v0/thing").status_code == 404
        Redirect.objects.create(source="/form", target="/x/")
        assert client.post("/form").status_code not in (301, 302)
