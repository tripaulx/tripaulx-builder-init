"""HTML of a public page -> Markdown of its reading content."""

from tests.project.sample.pages import PAGE

from tripaulx.site.agents import html_to_markdown

HTML = PAGE.replace("{extra}", "")


def test_keeps_the_reading_content():
    page = html_to_markdown(HTML, "https://fallback.example.com/about/")
    assert page.title == "About Acme"
    assert page.url == "https://acme.example.com/about/"  # the canonical wins
    assert page.lang == "en"
    assert page.body.startswith("# About Acme")
    assert "We sell **houses** by the sea." in page.body
    assert "- Open on Saturdays" in page.body


def test_links_become_absolute_and_noise_goes():
    body = html_to_markdown(HTML, "https://x.example.com/").body
    assert "[Talk to us](https://acme.example.com/contact/)" in body
    for noise in ("window.secret", "We use cookies", "Repeated frame", "Footer links"):
        assert noise not in body
    assert "Home" not in body  # the site's navigation
    assert "[](" not in body and "[ ](" not in body  # image-only links


def test_without_main_the_body_is_used_and_article_headers_stay():
    html = (
        "<html><head><title>Post</title></head><body>"
        "<header>Site</header><article><header><h1>Post title</h1></header>"
        "<p>Text</p></article></body></html>"
    )
    page = html_to_markdown(html, "https://acme.example.com/blog/post/")
    assert page.url == "https://acme.example.com/blog/post/"
    assert "# Post title" in page.body and "Site" not in page.body


def test_document_has_a_front_matter_and_a_token_estimate():
    page = html_to_markdown(HTML.replace("About Acme</title>", 'A: "B"</title>'), "u")
    document = page.document()
    assert document.startswith('---\ntitle: "A: \\"B\\""\nurl: https://acme')
    assert "lang: en\n---\n\n# About Acme" in document
    assert page.tokens() == len(document) // 4
