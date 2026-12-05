"""Vite manifest resolution and the template tags of a page's islands."""

import json

from django.template import Context, Template
from django.test import RequestFactory

from tripaulx.site import vite


def render(source, **context):
    template = Template("{% load tripaulx_vite %}" + source)
    return template.render(Context(context))


def test_entry_script_css_and_preloads(manifest):
    assert vite.asset_url("src/islands/listing.tsx") == (
        "/static/app/assets/listing-AbCd1234.js"
    )
    # CSS of the entry and of the shared chunks it imports, each once.
    assert vite.css_urls("src/islands/listing.tsx") == [
        "/static/app/assets/listing-EfGh5678.css",
        "/static/app/assets/tokens-MnOp3456.css",
    ]
    assert vite.preload_urls("src/islands/listing.tsx") == [
        "/static/app/assets/react-IjKl9012.js",
        "/static/app/assets/shared-QrSt7890.js",
    ]


def test_missing_entry_or_manifest_renders_nothing(manifest, settings):
    assert vite.asset_url("src/unknown.tsx") == ""
    assert vite.css_urls("src/unknown.tsx") == []
    settings.TRIPAULX = {**settings.TRIPAULX, "VITE_MANIFEST": "/nope/manifest.json"}
    assert vite.asset_url("src/islands/listing.tsx") == ""
    assert render('{% vite_entry "src/islands/listing.tsx" %}') == ""


def test_manifest_is_reread_when_the_file_changes(manifest):
    assert vite.asset_url("src/islands/listing.tsx").endswith("AbCd1234.js")
    data = json.loads(manifest.read_text())
    data["src/islands/listing.tsx"]["file"] = "assets/listing-Zz999999.js"
    manifest.write_text(json.dumps(data))
    import os

    stat = manifest.stat()
    os.utime(manifest, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert vite.asset_url("src/islands/listing.tsx").endswith("Zz999999.js")


def test_vite_entry_tags_carry_the_nonce(manifest):
    tag = '{% vite_entry "src/islands/listing.tsx" defer="" %}'
    html = render(tag, csp_nonce="n0nce")
    assert html.count('nonce="n0nce"') == 5  # 2 css + 2 preloads + module
    assets = "/static/app/assets"
    assert f'<link rel="stylesheet" href="{assets}/tokens-MnOp3456.css"' in html
    assert f'<link rel="modulepreload" href="{assets}/shared-QrSt7890.js"' in html
    assert html.endswith(
        '<script type="module" src="/static/app/assets/listing-AbCd1234.js" '
        'nonce="n0nce" defer=""></script>'
    )


def test_dev_server_only_while_debug(manifest, settings):
    settings.TRIPAULX = {
        **settings.TRIPAULX,
        "VITE_DEV_SERVER": "http://localhost:5173/",
    }
    settings.DEBUG = False
    assert vite.asset_url("src/islands/listing.tsx").startswith("/static/")
    assert render("{% vite_hmr %}") == ""

    settings.DEBUG = True
    assert vite.asset_url("src/islands/listing.tsx") == (
        "http://localhost:5173/src/islands/listing.tsx"
    )
    assert vite.css_urls("src/islands/listing.tsx") == []
    hmr = render("{% vite_hmr %}", csp_nonce="n")
    assert 'src="http://localhost:5173/@vite/client"' in hmr
    assert "@react-refresh" in hmr and hmr.count('nonce="n"') == 2


def test_nonce_comes_from_the_request_without_the_context_processor(manifest):
    request = RequestFactory().get("/")
    request._csp_nonce = "from-middleware"
    html = render('{% vite_entry "src/islands/listing.tsx" %}', request=request)
    assert 'nonce="from-middleware"' in html


def test_a_stylesheet_entry_is_a_link(manifest):
    record = {"file": "assets/site-Uv12Wx34.css", "isEntry": True}
    data = {"src/styles/site.css": record}
    manifest.write_text(json.dumps(data))
    vite._cache.clear()
    html = render('{% vite_entry "src/styles/site.css" %}', csp_nonce="n")
    assert html == (
        '<link rel="stylesheet" href="/static/app/assets/site-Uv12Wx34.css" nonce="n">'
    )
