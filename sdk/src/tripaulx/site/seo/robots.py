"""robots.txt: search engines and AI search welcome, training crawlers kept out.

The policy is the same for every site and comes from the settings
(``ROBOTS_DISALLOW``, ``ROBOTS_AI_ALLOW``, ``ROBOTS_AI_DENY`` and
``ROBOTS_CONTENT_SIGNAL``); a site only adds what is its own::

    Robots(extra_disallow=("/checkout/",))
"""

from __future__ import annotations

from collections.abc import Iterable

from django.http import HttpRequest

from ..conf import app_settings, site_name


def base_url(request: HttpRequest) -> str:
    """Return ``scheme://host`` of the request, without a trailing slash."""
    return request.build_absolute_uri("/").rstrip("/")


class Robots:
    """The robots.txt of a site."""

    def __init__(
        self,
        *,
        name: str = "",
        extra_disallow: Iterable[str] = (),
        extra_allow: Iterable[str] = (),
    ) -> None:
        """Keep the site's own additions to the shared policy."""
        self.name = name
        self.extra_disallow = tuple(extra_disallow)
        self.extra_allow = tuple(extra_allow)

    def disallow(self) -> list[str]:
        """Return the ``Disallow`` lines shared by every allowed crawler."""
        paths = (*app_settings.ROBOTS_DISALLOW, *self.extra_disallow)
        return [f"Disallow: {path}" for path in dict.fromkeys(paths)]

    def get_robots_content(self, request: HttpRequest) -> str:
        """Return the text of robots.txt."""
        rules = [*(f"Allow: {path}" for path in self.extra_allow), "Allow: /"]
        rules += self.disallow()
        lines = [f"# {self.name or site_name()}", "", "User-agent: *"]
        if signal := app_settings.ROBOTS_CONTENT_SIGNAL:
            lines.append(f"Content-Signal: {signal}")
        lines += rules
        for agent in app_settings.ROBOTS_AI_ALLOW:
            lines += ["", f"User-agent: {agent}", *rules]
        for agent in app_settings.ROBOTS_AI_DENY:
            lines += ["", f"User-agent: {agent}", "Disallow: /"]
        lines += ["", f"Sitemap: {base_url(request)}/sitemap.xml"]
        return "\n".join(lines) + "\n"
