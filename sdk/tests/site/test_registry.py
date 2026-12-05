"""The SEO registry: per-schema parts, the "*" default and global sitemaps."""

import pytest

from tripaulx.site.seo import registry


def test_own_entry_wins_over_the_default():
    registry.register("*", llms="default", agent_note="all")
    registry.register("acme", llms="acme")
    assert registry.get("llms", "acme") == "acme"
    assert registry.get("llms", "other") == "default"
    assert registry.get("agent_note", "acme") == "all"
    assert registry.get("robots", "acme") is None


def test_sitemaps_merge_global_default_and_own():
    registry.register_global({"blog": "global-blog", "pages": "global-pages"})
    registry.register_global(lambda schema: {"units": f"units-{schema}"})
    registry.register("*", sitemaps={"pages": "default-pages"})
    registry.register("acme", sitemaps={"blog": "acme-blog"})
    assert registry.sitemaps("acme") == {
        "blog": "acme-blog",
        "pages": "default-pages",
        "units": "units-acme",
    }


def test_a_failing_global_provider_is_skipped():
    def broken(schema):
        raise RuntimeError("down")

    registry.register_global(broken)
    registry.register("*", sitemaps={"pages": "p"})
    assert registry.sitemaps("acme") == {"pages": "p"}


def test_sections_by_prefix():
    registry.register("acme", llms_sections={"/blog/": "blog-llms"})
    assert registry.section("/blog/", "acme") == "blog-llms"
    assert registry.section("/shop/", "acme") is None


def test_agent_note_is_text_and_never_breaks():
    registry.register("acme", agent_note=lambda: "  Prices change daily.  ")
    assert registry.agent_note("acme") == "Prices change daily."

    def broken():
        raise RuntimeError("db down")

    registry.register("acme", agent_note=broken)
    assert registry.agent_note("acme") == ""


def test_unknown_parts_are_refused():
    with pytest.raises(TypeError):
        registry.register("acme", robot="typo")
