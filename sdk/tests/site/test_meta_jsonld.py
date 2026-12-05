"""Meta tags, JSON-LD and the public facts of the business."""

import json

from django.template import engines
from django.test import RequestFactory
from django.utils import translation

from tripaulx.site.seo import (
    Phone,
    PostalAddress,
    PublicFacts,
    SeoMeta,
    jsonld,
    meta,
    register,
)

FACTS = PublicFacts(
    name="Acme Homes",
    url="https://acme.example.com/",
    phone=Phone("5571999998888"),
    address=PostalAddress("Rua A, 10", "Barra", "Salvador", "BA", "40140-000"),
    same_as=("https://instagram.com/acme",),
)


def request():
    return RequestFactory().get("/imoveis/casa-1/", HTTP_HOST="acme.example.com")


def test_meta_renders_canonical_open_graph_and_twitter():
    with translation.override("pt-br"):
        html = meta.render(
            request(),
            SeoMeta(
                title="Casa <1>",
                description="Frente mar",
                image="img/og.jpg",
                alternates={"en": "/en/homes/1/"},
            ),
        )
    assert "<title>Casa &lt;1&gt;</title>" in html
    site = "http://acme.example.com"
    assert f'<link rel="canonical" href="{site}/imoveis/casa-1/">' in html
    assert f'<meta property="og:image" content="{site}/static/img/og.jpg">' in html
    assert '<meta property="og:locale" content="pt_BR">' in html
    assert '<meta name="twitter:card" content="summary_large_image">' in html
    assert 'hreflang="en" href="http://acme.example.com/en/homes/1/"' in html


def test_jsonld_cannot_close_the_script():
    raw = jsonld.dumps({"name": "</script><script>alert(1)</script> & co"})
    assert "</script>" not in raw and "<" not in raw
    assert json.loads(raw)["name"].startswith("</script>")


def test_organization_from_public_facts():
    block = jsonld.organization(FACTS, kind="RealEstateAgent")
    assert block["@type"] == "RealEstateAgent"
    assert block["@id"] == "https://acme.example.com/#organization"
    assert block["telephone"] == "+55-71-99999-8888"
    assert block["address"]["addressLocality"] == "Salvador"
    assert "legalName" not in block  # empty facts are left out


def test_phone_formats():
    assert FACTS.phone.display == "+55 (71) 99999-8888"
    assert FACTS.phone.whatsapp == "https://wa.me/5571999998888"
    assert Phone("14155550100").display == "+14155550100"


def test_template_tags_use_the_registered_facts():
    register("*", facts=lambda: FACTS)
    template = engines["django"].from_string(
        "{% load tripaulx_seo %}{% organization_jsonld %}"
        "{% public_facts as f %}[{{ f.phone.display }}]"
        '{% seo_head title="Home" description="Hi" %}'
    )
    req = request()
    req._csp_nonce = "n1"
    html = template.render({}, req)
    assert '<script type="application/ld+json" nonce="n1">{"@context"' in html
    assert "[+55 (71) 99999-8888]" in html
    assert "<title>Home</title>" in html


def test_seo_head_without_arguments_uses_the_site_name():
    template = engines["django"].from_string("{% load tripaulx_seo %}{% seo_head %}")
    assert "<title>Acme</title>" in template.render({}, request())
