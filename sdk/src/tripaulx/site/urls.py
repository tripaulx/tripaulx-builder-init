"""Routes of the site's indexes: robots.txt, sitemaps and llms.txt.

Put them first in both URLconfs (before any catch-all)::

    from tripaulx.site.urls import site_urlpatterns

    urlpatterns = [*site_urlpatterns(), ...]
"""

from __future__ import annotations

from django.urls import URLPattern, path, re_path

from . import views


def site_urlpatterns() -> list[URLPattern]:
    """Return the routes of robots.txt, the sitemaps and llms.txt."""
    return [
        path("robots.txt", views.robots_txt, name="site-robots"),
        path("llms.txt", views.llms_txt, name="site-llms"),
        path("llms-full.txt", views.llms_full_txt, name="site-llms-full"),
        re_path(
            r"^(?P<prefix>(?:[a-z0-9-]+/)+)llms\.txt$",
            views.llms_txt,
            name="site-llms-section",
        ),
        path("sitemap.xml", views.sitemap_xml, name="site-sitemap"),
        path(
            "sitemaps/<slug:name>.xml",
            views.sitemap_section,
            name="site-sitemap-section",
        ),
    ]
